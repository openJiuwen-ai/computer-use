// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreMedia
import CoreVideo
@preconcurrency import ScreenCaptureKit

/// Observes one bound stream without retaining or publishing any pixels.
final class PasteVisibilityFrames: NSObject, SCStreamOutput, SCStreamDelegate, @unchecked Sendable {
    private let lock = NSLock()
    private let size: (width: Int, height: Int)
    private let onReady: @Sendable () -> Void
    private let onStop: @Sendable (Error) -> Void
    private var ready = false
    private var ended = false

    init(width: Int, height: Int, onReady: @escaping @Sendable () -> Void = {}, onStop: @escaping @Sendable (Error) -> Void) {
        size = (width, height)
        self.onReady = onReady
        self.onStop = onStop
    }

    var isReady: Bool { lock.withLock { ready && !ended } }

    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen, lock.withLock({ !ready && !ended }),
            CMSampleBufferIsValid(sample), let pixels = sample.imageBuffer,
            let attachments = CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: false)
                as? [[SCStreamFrameInfo: Any]],
            (attachments.first?[.status] as? Int) == SCFrameStatus.complete.rawValue,
            CVPixelBufferGetPixelFormatType(pixels) == kCVPixelFormatType_32BGRA,
            CVPixelBufferGetWidth(pixels) == size.width, CVPixelBufferGetHeight(pixels) == size.height,
            Self.hasVisiblePixel(pixels)
        else { return }
        let first = lock.withLock {
            guard !ready, !ended else { return false }
            ready = true
            return true
        }
        if first { onReady() }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        invalidate()
        onStop(error)
    }

    func invalidate() { lock.withLock { ended = true } }

    static func hasVisiblePixel(_ pixels: CVPixelBuffer) -> Bool {
        guard CVPixelBufferLockBaseAddress(pixels, .readOnly) == kCVReturnSuccess else { return false }
        defer { CVPixelBufferUnlockBaseAddress(pixels, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(pixels) else { return false }
        let bytes = base.assumingMemoryBound(to: UInt8.self)
        let rowBytes = CVPixelBufferGetBytesPerRow(pixels)
        let width = CVPixelBufferGetWidth(pixels)
        let height = CVPixelBufferGetHeight(pixels)
        for y in 0..<height {
            let row = bytes + y * rowBytes
            // This scan also runs in the unoptimized development driver.
            var x = 0
            while x < width {
                if row[x * 4 + 3] != 0 { return true }
                x += 1
            }
        }
        return false
    }
}

/// A short-lived preparation owned independently of observation and picker
/// streams. A pending native start can finish after its caller's cutoff.
@MainActor final class PasteVisibilityLease {
    struct Source {
        enum Owner {
            case local
            case service(startUnconfirmed: @MainActor () -> Bool)
        }

        let stream: any WindowSharingStream
        let isReady: @MainActor () throws -> Bool
        let invalidate: @MainActor () -> Void
        var owner: Owner = .local

        @MainActor var startUnconfirmed: Bool {
            guard case .service(let check) = owner else { return false }
            return check()
        }

        @MainActor func stop() async throws {
            // Only the process holding the started stream can retire it.
            // An RPC error cannot acknowledge the peer's subscription.
            if case .service = owner { return try await stream.stopCapture() }
            try await ScreenCaptureReply.stopOwned(stream)
        }
    }

    private var source: Source?
    private var pending = false
    private var started = false
    private(set) var didStart = false
    private var released = false
    private var stopping = false
    private var ended = false
    private var retired = false
    private var failure: Error?
    private var waits = Set<Task<Void, Never>>()
    private let onEnd: @MainActor (PasteVisibilityLease) -> Void
    private let onEvent: @MainActor (String, NSError?) -> Void

    init(
        onEvent: @escaping @MainActor (String, NSError?) -> Void = { _, _ in },
        onEnd: @escaping @MainActor (PasteVisibilityLease) -> Void
    ) {
        self.onEvent = onEvent
        self.onEnd = onEnd
    }

    private func checkActive() throws -> Bool {
        guard started, !released, !ended else { return false }
        return try source?.isReady() == true
    }

    var isActive: Bool { (try? checkActive()) == true }

    // Start, first frame and stop are independent replies. A notification
    // only wakes a waiter. The lease and the original source decide readiness.
    func stateChanged() {
        for wait in waits { wait.cancel() }
    }

    private func waitForChange(until deadline: ContinuousClock.Instant) async {
        // Install the wakeup on the main actor before yielding. Each waiter
        // owns its deadline and cancellation, including concurrent cleanup.
        let timer = Task<Void, Never> {
            try? await Task.sleep(until: deadline, tolerance: .zero, clock: .continuous)
        }
        waits.insert(timer)
        defer { waits.remove(timer) }
        await withTaskCancellationHandler { await timer.value } onCancel: { timer.cancel() }
    }

    func begin(
        onStart: @escaping @MainActor () -> Void = {},
        stopped: @escaping @MainActor (Error) async -> Void = { _ in },
        _ build: @escaping @MainActor () async throws -> Source?
    ) {
        pending = true
        Task { @MainActor in
            defer {
                pending = false
                if released || !started { drain() }
                stateChanged()
            }
            do {
                guard let prepared = try await build(), !released else { return }
                source = prepared
                // The requested stream can affect the application's visibility
                // even when its first usable frame misses the deadline.
                onStart()
                try await NativeMetrics.measureDiagnosticAsync(.sharingStreamStart) {
                    try await prepared.stream.startCapture()
                }
                if !ended {
                    started = true
                    didStart = true
                    onEvent("paste_visibility_started", nil)
                }
            } catch {
                failure = error
                if !ended, let source, case .local = source.owner, WindowSharing.isUserStop(error as NSError) {
                    // A released lease no longer has a first-frame waiter. The
                    // owner can drain synchronously now that start has replied.
                    pending = false
                    await stopped(error)
                }
            }
        }
    }

    func waitForFrame(until deadline: TimeInterval) async throws -> Bool {
        let cutoff = min(deadline, RequestDiagnostics.deadline ?? .infinity)
        while true {
            try RequestDiagnostics.checkCancellation()
            if let failure { throw failure }
            if try checkActive() { return true }
            let remaining = cutoff - ProcessInfo.processInfo.systemUptime
            guard remaining > 0, !released, !ended, pending || started else { return false }
            await waitForChange(until: .now.advanced(by: .seconds(remaining)))
        }
    }

    func streamEnded(_ error: Error) {
        onEvent("paste_visibility_interrupted", error as NSError)
        failure = error
        started = false
        ended = true
        source?.invalidate()
        if !pending && !stopping { complete() }
        stateChanged()
    }

    /// Late starts are drained by their own completion. A failed stop leaves
    /// ownership in the session so shutdown can try to stop that exact stream.
    func release() {
        released = true
        source?.invalidate()
        drain()
        stateChanged()
    }

    @discardableResult func stop() async -> Bool {
        // A missed frame hands an installed, pending start to its owner.
        // Only the final cleanup waits for that start and its stop together.
        let handedOff = released && pending && source != nil
        release()
        var deadline = ContinuousClock.now.advanced(by: .milliseconds(120))
        if handedOff, let cutoff = RequestDiagnostics.deadline, cutoff.isFinite {
            let remaining = max(0, cutoff - ProcessInfo.processInfo.systemUptime)
            deadline = min(deadline, .now.advanced(by: .seconds(remaining)))
        }
        while (stopping || (handedOff && pending)) && ContinuousClock.now < deadline && !Task.isCancelled {
            await waitForChange(until: deadline)
        }
        // A released catalogue lookup can never reach native start. Once a
        // source is installed, a pending start may still need to be drained.
        return !started && !stopping && source?.startUnconfirmed != true && (!pending || source == nil)
    }

    func stopAfterUnavailable(
        failure: Error? = nil, onUnconfirmedStop: (PasteVisibilityLease) -> Void
    ) async throws {
        if !(await stop()) { onUnconfirmedStop(self) }
        if let failure { try RequestDiagnostics.rethrowCancellation(failure) }
        else { try RequestDiagnostics.checkCancellation() }
    }

    private func drain() {
        guard !pending, !stopping else { return }
        guard let source, started || source.startUnconfirmed else { complete(); return }
        stopping = true
        Task { @MainActor in
            do {
                try await source.stop()
                started = false
                onEvent("paste_visibility_stopped", nil)
            } catch {
                onEvent("paste_visibility_stop_failed", error as NSError)
            }
            stopping = false
            if !started && !source.startUnconfirmed { complete() }
            stateChanged()
        }
    }

    private func complete() {
        guard !retired else { return }
        retired = true
        source?.invalidate()
        source = nil
        ended = true
        onEnd(self)
    }
}

@MainActor enum PasteVisibilityCapture {
    @available(macOS 15.2, *)
    static func source(
        _ mapping: WindowGeometry.WindowMapping, owner: NativeProcessIdentity,
        deadline: TimeInterval, queue: DispatchQueue, onReady: @escaping @Sendable () -> Void = {},
        onStop: @escaping @Sendable (Error) -> Void
    ) async throws -> PasteVisibilityLease.Source? {
        guard CGPreflightScreenCaptureAccess() else { return nil }
        let eligible = {
            ProcessInfo.processInfo.systemUptime < deadline && matchesCoveredWindow(mapping, owner: owner)
        }
        let selected: (SCWindow, SCDisplay, SCContentFilter)? = try await NativeMetrics.measureDiagnosticAsync(
            .captureEnumeration
        ) {
            try await selectCatalogueEntry(eligible: eligible) { onScreenOnly in
                let catalog = try await ScreenCaptureReply.catalogue(
                    true, onScreenWindowsOnly: onScreenOnly)
                guard let target = catalog.windows.first(where: {
                    $0.windowID == mapping.id && $0.owningApplication?.processID == owner.pid
                        && $0.frame == mapping.frame
                }) else { return nil }
                let displays = catalog.displays.filter { $0.frame.contains(target.frame) }
                guard displays.count == 1, let display = displays.first else { return nil }
                let filter = SCContentFilter(display: display, including: [target])
                filter.includeMenuBar = false
                guard filter.includedWindows.count == 1, let included = filter.includedWindows.first,
                      included.windowID == mapping.id, included.owningApplication?.processID == owner.pid
                else { return nil }
                return (target, display, filter)
            }
        }
        guard let (target, display, filter) = selected else { return nil }

        let dimensions = WindowCapture.pixelDimensions(target.frame.size, maxDimension: 2048)
        let config = SCStreamConfiguration()
        config.width = dimensions.width
        config.height = dimensions.height
        config.pixelFormat = kCVPixelFormatType_32BGRA
        config.minimumFrameInterval = CMTime(value: 1, timescale: 15)
        config.queueDepth = 3
        config.showsCursor = false
        config.capturesAudio = false
        config.captureMicrophone = false
        config.includeChildWindows = false
        config.streamName = "Computer Use"
        config.sourceRect = target.frame.offsetBy(dx: -display.frame.minX, dy: -display.frame.minY)
        let frames = PasteVisibilityFrames(width: dimensions.width, height: dimensions.height, onReady: onReady, onStop: onStop)
        let stream = SCStream(filter: filter, configuration: config, delegate: frames)
        try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: queue)
        return .init(stream: stream, isReady: { frames.isReady }, invalidate: { frames.invalidate() })
    }

    static func selectCatalogueEntry<Value>(
        eligible: () -> Bool, load: (Bool) async throws -> Value?
    ) async throws -> Value? {
        // The retained target is on screen beneath an opaque window. The
        // narrower ScreenCaptureKit catalogue can still omit it during a change.
        for onScreenOnly in [true, false] {
            try RequestDiagnostics.checkCancellation()
            guard eligible() else { return nil }
            do {
                let entry = try await load(onScreenOnly)
                try RequestDiagnostics.checkCancellation()
                if let entry { return eligible() ? entry : nil }
            } catch {
                try RequestDiagnostics.rethrowCancellation(error)
                guard onScreenOnly, WindowCaptureRetry.permits(error, originalWindowKnown: true) else { throw error }
            }
        }
        return nil
    }

    static func matchesCoveredWindow(_ mapping: WindowGeometry.WindowMapping, owner: NativeProcessIdentity) -> Bool {
        guard let foreground = NSWorkspace.shared.frontmostApplication?.processIdentifier,
            foreground > 1, foreground != owner.pid, mapping.pid == owner.pid,
            NativeProcessIdentity.read(owner.pid) == owner,
            mapping.frame.width.isFinite, mapping.frame.height.isFinite, mapping.frame.width > 1, mapping.frame.height > 1,
            let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
                as? [[String: Any]]
        else { return false }
        return hasOpaqueCover(rows, window: mapping.id, owner: owner.pid, frame: mapping.frame)
    }

    static func hasOpaqueCover(
        _ rows: [[String: Any]], window: CGWindowID, owner: pid_t, frame: CGRect,
        isDecoration: @MainActor ([String: Any]) -> Bool = NativeDesktopDecoration.isDecoration
    ) -> Bool {
        func bounds(_ row: [String: Any]) -> CGRect? {
            guard let raw = row[kCGWindowBounds as String] as? [String: Any] else { return nil }
            return CGRect(dictionaryRepresentation: raw as CFDictionary)
        }
        guard let target = rows.firstIndex(where: {
            ($0[kCGWindowNumber as String] as? NSNumber)?.uint32Value == window
        }), (rows[target][kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == owner,
            (rows[target][kCGWindowLayer as String] as? NSNumber)?.intValue == 0,
            bounds(rows[target]) == frame
        else { return false }
        var tiles = [CGRect]()
        for row in rows[..<target] {
            guard let pid = (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value, pid > 1, pid != owner,
                (row[kCGWindowLayer as String] as? NSNumber)?.intValue == 0,
                (row[kCGWindowAlpha as String] as? NSNumber)?.doubleValue == 1,
                let cover = bounds(row), cover.intersects(frame), !isDecoration(row)
            else { continue }
            // A clear agent pointer panel tracks the entire host frame
            // with window alpha 1. Its process can also own a real preview.
            if cover.contains(frame) { return true }
            tiles.append(cover.intersection(frame))
        }
        guard tiles.count > 1 else { return false }
        // Between consecutive x edges the covering windows cannot change.
        // Require continuous vertical coverage in each strip, including at
        // fractional display coordinates. Overlap cannot fill an unrelated gap.
        tiles.sort { $0.minY < $1.minY }
        let edges = Set(tiles.flatMap { [$0.minX, $0.maxX] }).sorted()
        guard edges.first == frame.minX, edges.last == frame.maxX else { return false }
        for (left, right) in zip(edges, edges.dropFirst()) {
            var bottom = frame.minY
            for tile in tiles where tile.minX <= left && tile.maxX >= right {
                guard tile.minY <= bottom else { return false }
                bottom = max(bottom, tile.maxY)
                if bottom >= frame.maxY { break }
            }
            guard bottom >= frame.maxY else { return false }
        }
        return true
    }
}
