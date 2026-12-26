// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
@preconcurrency import ScreenCaptureKit
import CoreMedia
import CoreVideo

@MainActor protocol WindowSharingStream: AnyObject {
    func startCapture() async throws
    func stopCapture() async throws
}

extension SCStream: WindowSharingStream {}

/// Own the lifetime and system stop controls for both the legacy indicator
/// stream and an explicitly picker-authorized stream that supplies pixels.
@MainActor final class WindowSharing: NSObject, SCStreamDelegate, SCStreamOutput {
    private enum DrainSource { case user, host }

    @MainActor private final class CaptureStreamState {
        var interruption: NSError?

        var refusal: WindowCaptureRefused? {
            guard let interruption else { return nil }
            return WindowCaptureRefused.systemResponse(interruption)
        }
    }

    @MainActor private final class CaptureClaim {
        let manager: ObjectIdentifier
        let id = UUID()
        var streams: [CGWindowID: CaptureStreamState] = [:]
        var hasRemoteCapture = false
        var expiry: Task<Void, Never>?

        init(manager: ObjectIdentifier) { self.manager = manager }
    }
    @TaskLocal private static var captureClaim: CaptureClaim?

    @MainActor private final class PickerStream {
        let grant: PickerWindowAuthorizations.Grant
        let stream: SCStream
        let frames: WindowStreamFrames
        let configuration: PickerStreamConfiguration

        init(
            grant: PickerWindowAuthorizations.Grant, stream: SCStream, frames: WindowStreamFrames, width: Int, height: Int
        ) {
            self.grant = grant
            self.stream = stream
            self.frames = frames
            configuration = PickerStreamConfiguration(width: width, height: height)
        }
    }

    private struct Entry {
        let stream: any WindowSharingStream
        let owner: NSRunningApplication
        let ownerPID: pid_t
        let state: CaptureStreamState
        // nil is retained by the session. A provisional stream stays available
        // only while at least one capture needs it.
        var captures: Set<UUID>?
        var started = false
        var stopping = false
        var drainAttempt: DrainSource?
        var picker: PickerStream?
        var live: WindowStreamFrames?
        var liveSize: CGSize?
    }
    private var windows: [CGWindowID: Entry] = [:]
    let transfer = WindowFrameTransfer()
    private let starts = ScreenCaptureReply.Starts()
    var windowCleanupConfirmed: Bool { starts.isEmpty && windows.isEmpty }
    private var pendingMediaClaims = [String: CaptureClaim]()
    // Target a ~44 ms interval between samples. Running the desktop-independent
    // stream at display refresh rate made WindowServer queries contend with
    // the AX walk on full-size windows. Explicit watch streams set their own rate.
    private static let liveFPS: Int32 = 23
    // AX can publish a response before the window compositor. Keep a
    // post-input floor for each live stream, on the same clock as SCStream.
    private static let repaintTicks = CMClockConvertHostTimeToSystemUnits(CMTime(value: 2, timescale: 60))
    private var awaitingRepaint = Set<CGWindowID>()
    private var repaint: UInt64 = 0

    func inputMayChangeWindows(_ ids: Set<CGWindowID>, at time: UInt64 = mach_absolute_time()) {
        awaitingRepaint = ids
        repaint = time + Self.repaintTicks
    }

    func repaintThreshold(_ id: CGWindowID) -> UInt64? {
        awaitingRepaint.contains(id) ? repaint : nil
    }

    func didValidateFrame(_ id: CGWindowID) { awaitingRepaint.remove(id) }

    func hasLiveStream(_ id: CGWindowID) -> Bool {
        guard let entry = windows[id] else { return false }
        return entry.started && entry.live != nil
    }

    var startedWindowIDs: Set<CGWindowID> {
        if CaptureServiceChannel.isAvailable { return CaptureServiceChannel.shared.startedWindowIDs }
        if CaptureServiceChannel.framesAvailable {
            return CaptureServiceChannel.shared.startedWindowIDs.union(windows.compactMap { $0.value.started ? $0.key : nil })
        }
        return Set(windows.compactMap { $0.value.started ? $0.key : nil })
    }
    private var pasteVisibility: PasteVisibilityLease?
    private(set) var recentVisibility = RecentVisibility()
    private let queue = DispatchQueue(label: "computer-use.sharing-frames")
    private var stoppedByUser = false
    private var closing = false
    private var stopTask: Task<Void, Never>?
    private let ownerTerminated: (NSRunningApplication) -> Bool
    var onWindowStream: ((CGWindowID, Bool) -> Void)?
    var onPreviewStreamEnded: ((SCStream) -> Void)?
    let pickerOnly: Bool
    private let pickerAuthorizations = PickerWindowAuthorizations()
    var onUserStop: (() -> Void)?
    // A nil window reports a user stop for the whole session. A named window
    // interrupts setup only if it belongs to the active preparation batch.
    var onPickerPreparationInterrupted: ((CGWindowID?, Error) -> Bool)?

    init(pickerOnly: Bool = false, ownerTerminated: @escaping (NSRunningApplication) -> Bool = { $0.isTerminated }) {
        self.pickerOnly = pickerOnly
        self.ownerTerminated = ownerTerminated
        super.init()
        if CaptureServiceChannel.isAvailable || CaptureServiceChannel.framesAvailable {
            CaptureServiceChannel.shared.observe("sharing.userStopped", owner: self) { [weak self] _ in
                guard let self, !self.stoppedByUser else { return }
                self.stoppedByUser = true
                _ = self.onPickerPreparationInterrupted?(nil, Self.userStopFailure)
                self.onUserStop?()
                Task { @MainActor in await self.drain(from: .user) }
            }
        }
    }

    static func pickerWindowOwner(_ id: CGWindowID) -> NativeProcessIdentity? {
        guard case .present(let row) = WindowServerInfo.read(id),
            let pid = (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value, pid > 1
        else { return nil }
        return NativeProcessIdentity.read(pid)
    }

    private static func windowConfiguration(width: Int, height: Int, fps: Int32 = 12) -> SCStreamConfiguration {
        let config = SCStreamConfiguration()
        config.width = width
        config.height = height
        config.pixelFormat = kCVPixelFormatType_32BGRA
        config.minimumFrameInterval = CMTime(value: 1, timescale: fps)
        config.queueDepth = 3
        config.showsCursor = false
        config.scalesToFit = true
        config.capturesAudio = false
        config.ignoreShadowsSingleWindow = true
        config.ignoreGlobalClipSingleWindow = true
        config.streamName = "Computer Use"
        if #available(macOS 14.2, *) { config.includeChildWindows = false }
        return config
    }

    @available(macOS 15.2, *)
    func startPickerStream(_ filter: SCContentFilter, window id: CGWindowID, owner: NativeProcessIdentity) async throws {
        try checkAvailable()
        try Task.checkCancellation()
        guard pickerOnly, windows[id] == nil, let app = NSRunningApplication(processIdentifier: owner.pid),
            !app.isTerminated, let info = WindowServerInfo.window(id),
            let raw = info[kCGWindowBounds as String] as? [String: Any],
            let frame = CGRect(dictionaryRepresentation: raw as CFDictionary),
            frame.width.isFinite, frame.height.isFinite, frame.width > 1, frame.height > 1
        else { throw DriverError("the original picker window has no capturable frame", code: .observationIncomplete) }
        let (width, height) = WindowCapture.pixelDimensions(frame.size, maxDimension: 2048)
        let grant = try pickerAuthorizations.authorize(filter, window: id, owner: owner)
        let frames = WindowStreamFrames(reportStop: { [weak self] stream, error in
            self?.stream(stream, didStopWithError: error)
        })
        let stream = SCStream(filter: grant.filter, configuration: Self.windowConfiguration(width: width, height: height),
                              delegate: frames)
        let selected = PickerStream(grant: grant, stream: stream, frames: frames, width: width, height: height)
        do {
            try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: queue)
            try await start(stream, in: id, owner: app, picker: selected)
            try Task.checkCancellation()
            try pickerAuthorizations.requireCurrent(grant)
            try frames.checkTerminal()
            guard windows[id]?.picker === selected else {
                throw DriverError("the selected stream stopped during setup", code: .observationIncomplete)
            }
        } catch {
            let cleanup = Task { @MainActor in await self.revokePickerStream(stream) }
            await cleanup.value
            frames.stop()
            pickerAuthorizations.revoke(grant)
            throw error
        }
    }

    func pickerSelectionChanged(_ stream: SCStream) async {
        guard let id = windows.first(where: { $0.value.picker?.stream === stream })?.key else { return }
        let error = DriverError("the prepared window's sharing selection changed", code: .observationIncomplete)
        if onPickerPreparationInterrupted?(id, error) == true { await discardPickerStreams() }
        else { await revokePickerStream(stream) }
    }

    private func revokePickerStream(_ stream: SCStream) async {
        guard let (id, entry) = windows.first(where: { $0.value.picker?.stream === stream }), let selected = entry.picker
        else { return }
        pickerAuthorizations.revoke(selected.grant)
        selected.frames.stop()
        onPreviewStreamEnded?(stream)
        guard entry.started, !entry.stopping else { return }
        do { try await retire(id, entry: entry) }
        catch { reportStopFailure(error, in: id) }
    }

    func discardPickerStreams() async {
        pickerAuthorizations.revokeAll()
        for stream in windows.values.compactMap({ $0.picker?.stream }) {
            await revokePickerStream(stream)
        }
    }

    func previewPickerStream(window id: CGWindowID, owner: NativeProcessIdentity) throws -> (stream: SCStream, frames: WindowStreamFrames)? {
        guard pickerOnly else { return nil }
        try requirePreparedPickerStream(window: id, owner: owner)
        guard let selected = windows[id]?.picker else { throw PickerWindowAuthorizationFailure.authorizationEnded }
        return (selected.stream, selected.frames)
    }

    func requirePreparedPickerStream(window id: CGWindowID, owner: NativeProcessIdentity) throws {
        try checkAvailable()
        guard let entry = windows[id], let picker = entry.picker, picker.grant.owner == owner else {
            throw DriverError("a prepared picker window stopped sharing before setup completed", code: .observationIncomplete)
        }
        _ = try requireCaptureStream(entry.state, for: id)
    }

    func pickerImage(_ mapping: WindowGeometry.WindowMapping, owner app: NSRunningApplication) async throws -> CGImage {
        try checkAvailable()
        try RequestDiagnostics.checkObservationBudget()
        guard pickerOnly, let entry = windows[mapping.id], let selected = entry.picker,
            mapping.pid == app.processIdentifier, selected.grant.owner.pid == mapping.pid,
            try reuseStartedStream(in: mapping.id, owner: app)
        else {
            throw DriverError("this window has no active picker-authorized stream", code: .observationIncomplete)
        }
        func check() throws {
            try RequestDiagnostics.checkCancellation()
            try checkAvailable()
            _ = try requireCaptureStream(entry.state, for: mapping.id)
        }
        let image = try await selected.frames.image(mapping: mapping, check: check) { requestedAt in
            try await selected.configuration.ensure(
                width: mapping.width, height: mapping.height,
                prepare: {
                    try RequestDiagnostics.checkObservationBudget()
                    selected.frames.configurationWillChange(at: requestedAt)
                }, update: {
                    try await selected.stream.updateConfiguration(
                        Self.windowConfiguration(width: mapping.width, height: mapping.height))
                }, validate: check)
        }
        try check()
        return image
    }

    private var currentCapture: CaptureClaim? {
        guard let claim = Self.captureClaim, claim.manager == ObjectIdentifier(self) else { return nil }
        return claim
    }

    /// A first image can fail after its parallel stream already started.
    /// Keep the stream in the session only once a capture using it succeeds.
    func withCapture<Value>(_ collect: @MainActor () async throws -> Value) async throws -> Value {
        let claim = CaptureClaim(manager: ObjectIdentifier(self))
        do {
            let result = try await Self.$captureClaim.withValue(claim, operation: collect)
            try commitCapture(claim)
            if claim.hasRemoteCapture {
                _ = try await CaptureServiceChannel.shared.call("window.commit", ["claim": claim.id.uuidString])
            }
            return result
        } catch {
            // Drain under the same call even when its collection task was cancelled.
            let cleanup = Task { @MainActor in
                if claim.hasRemoteCapture {
                    _ = try? await CaptureServiceChannel.shared.call("window.abort", ["claim": claim.id.uuidString])
                }
                await abandonCapture(claim)
            }
            await cleanup.value
            // Rollback can deliver a confirmed refusal for one of this attempt's streams.
            if !Task.isCancelled, WindowCaptureRetry.refusalOutranks(error),
               let refusal = claim.streams.values.compactMap({ $0.refusal }).first
            {
                throw refusal
            }
            throw error
        }
    }

    private func commitCapture(_ claim: CaptureClaim) throws {
        // A terminal callback can arrive as collection returns to the
        // caller. Commit only the same streams the image attempt verified.
        if !claim.streams.isEmpty {
            try checkAvailable()
            for (id, expected) in claim.streams {
                let entry = try requireCaptureStream(expected, for: id)
                // AppKit can confirm that the retained process exited before
                // the ScreenCaptureKit stop callback reaches this actor.
                if entry.ownerPID > 0, ownerTerminated(entry.owner) {
                    try RequestDiagnostics.checkCancellation()
                    throw ObservationChanged("the original screenshot owner exited during capture")
                }
            }
        }
        try RequestDiagnostics.checkCancellation()
        for id in windows.keys where windows[id]?.captures?.contains(claim.id) == true {
            windows[id]?.captures = nil
        }
    }

    /// Defer sharing ownership until the execution driver validates its original AX binding.
    func claimForRemotePixels() -> String? {
        guard let claim = currentCapture else { return nil }
        claim.hasRemoteCapture = true
        return claim.id.uuidString
    }

    func stageRemoteCapture<Value>(_ ticket: String?, operation: @MainActor () async throws -> Value) async throws -> Value {
        guard let ticket else { return try await operation() }
        guard pendingMediaClaims[ticket] == nil else { throw DriverError("duplicate capture transaction", code: .invalidRequest) }
        let claim = CaptureClaim(manager: ObjectIdentifier(self))
        pendingMediaClaims[ticket] = claim
        do {
            let result = try await Self.$captureClaim.withValue(claim, operation: operation)
            try RequestDiagnostics.checkCancellation()
            guard pendingMediaClaims[ticket] === claim else { throw CancellationError() }
            // The driver may lose its final commit/abort when its original deadline expires.
            // This ticket owns only provisional streams. Committed streams and other clients survive.
            let now = ProcessInfo.processInfo.systemUptime
            let remaining = max(0, (RequestDiagnostics.deadline ?? now + 30) - now)
            claim.expiry = Task { @MainActor [weak self] in
                do { try await Task.sleep(for: .seconds(remaining)) } catch { return }
                try? await self?.finishRemoteCapture(ticket, commit: false)
            }
            return result
        } catch {
            pendingMediaClaims.removeValue(forKey: ticket)
            let cleanup = Task { @MainActor in await abandonCapture(claim) }
            await cleanup.value
            if !Task.isCancelled, WindowCaptureRetry.refusalOutranks(error),
               let refusal = claim.streams.values.compactMap({ $0.refusal }).first { throw refusal }
            throw error
        }
    }

    func finishRemoteCapture(_ ticket: String, commit: Bool) async throws {
        guard let claim = pendingMediaClaims.removeValue(forKey: ticket) else {
            if commit { throw DriverError("window capture transaction expired", code: .observationIncomplete) }
            return
        }
        claim.expiry?.cancel()
        if commit {
            do { try commitCapture(claim) }
            catch { await abandonCapture(claim); throw error }
        } else {
            await abandonCapture(claim)
        }
    }

    private func abandonCapture(_ claim: CaptureClaim) async {
        for (id, state) in claim.streams {
            if let entry = windows[id], entry.state === state, let selected = entry.picker,
                !pickerAuthorizations.isCurrent(selected.grant) {
                await revokePickerStream(selected.stream)
            }
        }
        for id in windows.keys {
            guard var entry = windows[id], entry.captures?.remove(claim.id) != nil else { continue }
            windows[id] = entry
            guard entry.captures?.isEmpty == true, !entry.stopping else { continue }
            if !entry.started, claim.streams[id] === entry.state {
                // This request retained a failed startup only to receive its delegate.
                removeWindow(id)
                continue
            }
            do { try await retire(id, entry: entry) }
            catch { reportStopFailure(error, in: id) }
        }
    }

    static var userStopFailure: DriverError {
        DriverError(
            "window sharing was stopped by the user; this execution session is suspended", code: .desktopUnavailable,
            next: "ask whether to resume; if authorized, call computer_use_reset and read the app again",
            captureAccessUnavailable: true)
    }

    func checkAvailable() throws {
        if stoppedByUser { throw Self.userStopFailure }
        if closing { throw CancellationError() }
    }

    func validateCaptureStream(for id: CGWindowID) throws {
        guard let expected = currentCapture?.streams[id] else { return }
        _ = try requireCaptureStream(expected, for: id)
    }

    private func requireCaptureStream(_ expected: CaptureStreamState, for id: CGWindowID) throws -> Entry {
        if let current = windows[id], current.state === expected, current.started, !current.stopping {
            if let selected = current.picker {
                do { try pickerAuthorizations.requireCurrent(selected.grant) }
                catch {
                    if !pickerAuthorizations.isCurrent(selected.grant) { selected.frames.stop() }
                    throw error
                }
                try selected.frames.checkTerminal()
            }
            return current
        }
        if let refusal = expected.refusal { throw refusal }
        let detail = "the original window stopped sharing during screenshot capture"
        if let interruption = expected.interruption, WindowCaptureRetry.permits(interruption, originalWindowKnown: true) {
            throw WindowCapturePending(description: detail)
        }
        throw DriverError(detail, code: .observationIncomplete)
    }

    /// The same sharing claim owns both the system indicator and the exact
    /// full-size output. Never select a window by an app name or title here.
    func windowPixels(
        _ mapping: WindowGeometry.WindowMapping, source: SCWindow?, after requestedAt: UInt64
    ) async throws -> WindowPixels {
        let id = mapping.id
        let size = CGSize(width: mapping.width, height: mapping.height)
        func check() throws {
            try checkAvailable()
            try RequestDiagnostics.checkCancellation()
            guard !pickerOnly, MediaWindow.current(id, owner: mapping.pid)?.frame == mapping.frame else {
                throw WindowCapturePending(description: "window stream owner or geometry changed")
            }
        }
        try check()
        guard let owner = NSRunningApplication(processIdentifier: mapping.pid), !owner.isTerminated else {
            throw ObservationChanged("window stream owner exited")
        }
        func exactWindow() async throws -> SCWindow {
            if let source { return source }
            let candidates = try await MediaWindow.localWindows(pid: mapping.pid)
            guard let window = candidates.first(where: { $0.windowID == id && $0.frame == mapping.frame }) else {
                throw WindowCapturePending(description: "window stream source is no longer available")
            }
            try check()
            return window
        }
        // Prefer the existing exact-window watch when a client already owns it.
        if let live = try await FrameStreamPool.pixels(mapping, after: requestedAt),
           (try? WindowCapture.requireVisiblePixels(live.image)) != nil {
            try check()
            return live
        }
        let frames: WindowStreamFrames
        let warm = windows[id]?.live != nil && windows[id]?.liveSize == size
        if warm, let previous = windows[id]?.live, try reuseStartedStream(in: id, owner: owner) {
            frames = previous
        } else {
            let window = try await exactWindow()
            if let previous = windows[id] {
                guard previous.picker == nil, previous.captures == nil, previous.started else {
                    return try await WindowCapture.readPixels(window, mapping: mapping, sharing: self)
                }
                try await retire(id, entry: previous)
            }
            try check()
            frames = WindowStreamFrames(reportStop: { [weak self] stream, error in
                self?.stream(stream, didStopWithError: error)
            })
            let config = Self.windowConfiguration(width: mapping.width, height: mapping.height, fps: Self.liveFPS)
            let stream = SCStream(filter: SCContentFilter(desktopIndependentWindow: window),
                                  configuration: config, delegate: frames)
            try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: queue)
            try await start(stream, in: id, owner: owner)
            windows[id]?.live = frames
            windows[id]?.liveSize = size
        }
        do {
            let image = try await frames.windowPixels(
                after: requestedAt, mapping: mapping,
                check: {
                    try self.checkAvailable()
                    try self.validateCaptureStream(for: id)
                }, waitLimit: warm ? .milliseconds(55) : .milliseconds(180), poll: .milliseconds(1))
            try check()
            diagnose(["kind": "fast_window_frame", "window": id, "warm": warm, "stream": true])
            return image
        } catch is WindowCapturePending {
            // A missing/ambiguous stream frame does not take away one-shot capture.
            try check()
            try frames.checkTerminal()
            try validateCaptureStream(for: id)
            diagnose(["kind": "fast_window_frame", "window": id, "warm": warm, "stream": false])
            return try await WindowCapture.readPixels(exactWindow(), mapping: mapping, sharing: self)
        }
    }

    func include(_ window: SCWindow) async throws {
        try checkAvailable()
        guard let pid = window.owningApplication?.processID, let owner = NSRunningApplication(processIdentifier: pid),
            !owner.isTerminated
        else { throw ObservationChanged("capture indicator target exited") }
        if try reuseStartedStream(in: window.windowID, owner: owner) { return }
        if let previous = windows[window.windowID] {
            try await retire(window.windowID, entry: previous)
        }
        let config = SCStreamConfiguration()
        // A low-rate preview is enough for the system sharing UI. It never
        // substitutes for full-resolution stream pixels or one-shot screenshots.
        let scale = min(1, 640 / max(window.frame.width, window.frame.height))
        config.width = max(2, Int(window.frame.width * scale))
        config.height = max(2, Int(window.frame.height * scale))
        config.minimumFrameInterval = CMTime(value: 1, timescale: 1)
        config.queueDepth = 3
        config.showsCursor = false
        config.capturesAudio = false
        config.streamName = "Computer Use"
        if #available(macOS 14.2, *) { config.includeChildWindows = false }
        let stream = SCStream(
            filter: SCContentFilter(desktopIndependentWindow: window), configuration: config, delegate: self)
        try stream.addStreamOutput(self, type: .screen, sampleHandlerQueue: queue)
        try await start(stream, in: window.windowID, owner: owner)
    }

    /// A renderer can defer occlusion for a second after a target-only
    /// stream ends. The transition hint covers that delay and the notification
    /// lag. It is never evidence of current visibility or input ownership.
    struct RecentVisibility {
        private let lifetime = Duration.seconds(2)
        private var ends = [CGWindowID: (owner: NativeProcessIdentity, at: ContinuousClock.Instant)]()

        mutating func stopped(
            _ window: CGWindowID, owner: NativeProcessIdentity, at now: ContinuousClock.Instant = .now
        ) {
            ends = ends.filter { $0.value.at.duration(to: now) < lifetime }
            ends[window] = (owner, now)
        }

        func owner(_ window: CGWindowID, at now: ContinuousClock.Instant = .now) -> NativeProcessIdentity? {
            guard let last = ends[window], last.at <= now, last.at.duration(to: now) < lifetime else { return nil }
            return last.owner
        }
    }

    enum VisibilityPurpose {
        case paste, read(String), editor(String), wheel(String), drag(String)

        var diagnostic: (prefix: String, operation: String)? {
            switch self {
            case .paste: return nil
            case .read(let operation): return ("read", operation)
            case .editor(let operation): return ("editor", operation)
            case .wheel(let operation): return ("wheel", operation)
            case .drag(let operation): return ("drag", operation)
            }
        }
    }

    /// One short lease for an already selected, fully covered original window.
    /// Picker grants deliberately permit only their originally selected filter.
    func prepareWindowVisibility(
        _ mapping: WindowGeometry.WindowMapping, owner: NSRunningApplication, purpose: VisibilityPurpose,
        requiresVisibility: (TimeInterval) throws -> Bool = { _ in true },
        onStart: @escaping @MainActor () -> Void = {}, onUnconfirmedStop: (PasteVisibilityLease) -> Void
    ) async throws -> PasteVisibilityLease? {
        try RequestDiagnostics.checkCancellation()
        guard !pickerOnly, !closing, !stoppedByUser, pasteVisibility == nil,
            #available(macOS 15.2, *),
            let identity = NativeProcessIdentity.read(owner.processIdentifier), !owner.isTerminated
        else { return nil }
        let now = ProcessInfo.processInfo.systemUptime
        let deadline = min(now + 0.5, RequestDiagnostics.deadline.map { $0 - 0.15 } ?? .infinity)
        guard deadline > now, PasteVisibilityCapture.matchesCoveredWindow(mapping, owner: identity),
            try requiresVisibility(deadline) else { return nil }

        let report: @MainActor (String, NSError?) -> Void = { kind, error in
            var fields: [String: Any] = ["kind": kind, "window": mapping.id, "pid": identity.pid,
                                         "monotonicNs": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)]
            if let diagnostic = purpose.diagnostic {
                fields["kind"] = diagnostic.prefix + kind.dropFirst("paste".count)
                fields["operation"] = diagnostic.operation
            }
            if let error {
                fields["domain"] = error.domain
                fields["code"] = error.code
            }
            diagnose(fields)
        }
        let lease = PasteVisibilityLease(onEvent: report) { [weak self] ended in
            guard let self, self.pasteVisibility === ended else { return }
            self.pasteVisibility = nil
            if ended.didStart { self.recentVisibility.stopped(mapping.id, owner: identity) }
        }
        pasteVisibility = lease
        let stopped: @MainActor @Sendable (Error) async -> Void = { [weak self, weak lease] error in
            guard let self, let lease, self.pasteVisibility === lease else { return }
            lease.streamEnded(error)
            if Self.isUserStop(error as NSError) { await self.suspendForUserStop() }
        }
        let onChange: @MainActor @Sendable () -> Void = { [weak lease] in lease?.stateChanged() }
        lease.begin(onStart: onStart, stopped: stopped) { [queue] in
            if CaptureServiceChannel.isAvailable {
                return try await RemotePasteVisibilityStream.source(
                    mapping, owner: identity, deadline: deadline, onChange: onChange, stopped: stopped)
            }
            return try await PasteVisibilityCapture.source(
                mapping, owner: identity, deadline: deadline, queue: queue,
                onReady: { Task { @MainActor in onChange() } }
            ) { error in
                Task { await stopped(error) }
            }
        }
        do {
            let ready = try await NativeMetrics.measureDiagnosticAsync(.observationWait) {
                try await lease.waitForFrame(until: deadline)
            }
            if ready,
                PasteVisibilityCapture.matchesCoveredWindow(mapping, owner: identity), lease.isActive
            {
                report("paste_visibility_ready", nil)
                return lease
            }
        } catch {
            try await lease.stopAfterUnavailable(failure: error, onUnconfirmedStop: onUnconfirmedStop)
            if Self.isUserStop(error as NSError) { await suspendForUserStop() }
            report("paste_visibility_unavailable", error as NSError)
            return nil
        }
        try await lease.stopAfterUnavailable(onUnconfirmedStop: onUnconfirmedStop)
        return nil
    }

    func reuseStartedStream(in id: CGWindowID, owner: NSRunningApplication) throws -> Bool {
        guard let entry = windows[id], entry.owner == owner, !entry.owner.isTerminated else { return false }
        // A stream that failed to stop remains owned and must be drained
        // before reuse. A second capture cannot adopt an in-flight stop.
        guard entry.started, !entry.stopping else {
            throw DriverError("system capture indicator is changing", code: .observationIncomplete)
        }
        guard entry.captures?.isEmpty != true else { return false }
        if let claim = currentCapture {
            windows[id]?.captures?.insert(claim.id)
            claim.streams[id] = entry.state
        }
        RequestDiagnostics.metrics?.count(.sharingStreamReuse)
        return true
    }

    func start(_ stream: any WindowSharingStream, in id: CGWindowID, owner: NSRunningApplication) async throws {
        try await start(stream, in: id, owner: owner, picker: nil)
    }

    private func start(
        _ stream: any WindowSharingStream, in id: CGWindowID, owner: NSRunningApplication, picker: PickerStream?
    ) async throws {
        try checkAvailable()
        // Retiring a previous stream can finish after cancellation or the image cutoff.
        try RequestDiagnostics.checkObservationBudget()
        let streamState = CaptureStreamState()
        let ownerPID = owner.processIdentifier
        let claim = currentCapture
        windows[id] = Entry(
            stream: stream, owner: owner, ownerPID: ownerPID, state: streamState, captures: claim.map { [$0.id] },
            picker: picker)
        do {
            let metric = RequestDiagnostics.metrics?.start(.sharingStreamStart)
            defer { metric?.end() }
            try await starts.start(stream, onLateFailure: { [weak self] failure in
                if Self.isUserStop(failure) { await self?.suspendForUserStop() }
            })
        } catch {
            let recoverable = WindowCaptureRetry.permits(error, originalWindowKnown: true)
            if windows[id]?.stream === stream {
                if let claim, recoverable {
                    // The exact delegate may arrive while the paired pixel request drains.
                    claim.streams[id] = streamState
                } else {
                    removeWindow(id)
                }
            }
            // ReplayKit can deliver the completion before its delegate callback.
            // Keep a real user stop even after we retire the pending entry.
            if Self.isUserStop(error as NSError) { await suspendForUserStop() }
            try checkAvailable()
            // The delegate can report denial before a different start error.
            if let refusal = streamState.refusal { throw refusal }
            let detail = "system capture indicator could not start: \(error)"
            if let refusal = WindowCaptureRefused.systemResponse(error, detail: detail) { throw refusal }
            // Let the enclosing capture recheck its original window and budget.
            if recoverable {
                throw WindowCapturePending(description: detail)
            }
            throw DriverError(detail)
        }
        guard !closing, windows[id]?.stream === stream else {
            // Stop only once start has succeeded. stop() cannot stop a
            // pending SCStream. Keep cleanup with this call, but decouple it
            // from the cancellation that may have arrived during startup.
            let tracked = windows[id]?.stream === stream
            if tracked {
                markStarted(id)
                windows[id]?.stopping = true
            }
            let cleanup = Task { @MainActor in await stopStarted(stream, in: id, tracked: tracked) }
            await cleanup.value
            try checkAvailable()
            if let refusal = streamState.refusal { throw refusal }
            throw DriverError("system capture indicator ended during startup", code: .observationIncomplete)
        }
        markStarted(id)
        claim?.streams[id] = streamState
        diagnose(["kind": "window_sharing_started", "window": id, "pid": ownerPID])
    }

    private func markStarted(_ id: CGWindowID) {
        windows[id]?.started = true
        onWindowStream?(id, true)
    }

    private func removeWindow(_ id: CGWindowID) {
        windows[id]?.live?.stop()
        if windows.removeValue(forKey: id)?.started == true { onWindowStream?(id, false) }
    }

    func stop() async {
        transfer.close()
        for claim in pendingMediaClaims.values { claim.expiry?.cancel() }
        pendingMediaClaims.removeAll()
        await drain(from: .host)
        _ = await starts.finish()
        if CaptureServiceChannel.isAvailable || CaptureServiceChannel.framesAvailable {
            await CaptureServiceChannel.shared.closeSession()
        }
    }

    private func drain(from source: DrainSource) async {
        closing = true
        await pasteVisibility?.stop()
        while true {
            if let stopTask {
                await stopTask.value
                continue
            }
            // The request still owns pending starts and in-flight rollbacks.
            // Recheck after joining a drain: a failed rollback can become
            // eligible while the system is stopping another stream.
            let entries = windows.filter { _, entry in
                entry.started && !entry.stopping && entry.drainAttempt != .host && entry.drainAttempt != source
            }
            guard !entries.isEmpty else { return }
            for id in entries.keys {
                windows[id]?.stopping = true
                windows[id]?.drainAttempt = source
            }
            // The delegate and driver share one uncancelled drain. A failed
            // user drain leaves one stop opportunity for host shutdown.
            stopTask = Task { @MainActor in
                defer { stopTask = nil }
                for (id, entry) in entries {
                    await stopStarted(entry.stream, in: id, tracked: true)
                }
            }
        }
    }

    private func retire(_ id: CGWindowID, entry: Entry) async throws {
        guard !entry.stopping else {
            throw DriverError("system capture indicator is already stopping", code: .observationIncomplete)
        }
        windows[id]?.stopping = true
        try await finishRetirement(id, stream: entry.stream)
    }

    private func finishRetirement(_ id: CGWindowID, stream: any WindowSharingStream) async throws {
        guard let entry = windows[id], entry.stream === stream else { return }
        if let selected = entry.picker {
            pickerAuthorizations.revoke(selected.grant)
            selected.frames.stop()
        }
        defer {
            if windows[id]?.stream === stream { windows[id]?.stopping = false }
        }
        do {
            try await endStream(stream, in: id)
        } catch {
            guard Self.isUserStop(error as NSError) else { throw error }
            // An exact user-stop completion can arrive before the delegate.
            // Reuse its identity and drain rules, including host-owned shutdown.
            await streamStopped(stream, with: error)
            return
        }
        if windows[id]?.stream === stream { removeWindow(id) }
    }

    private func endStream(_ stream: any WindowSharingStream, in id: CGWindowID) async throws {
        if let stream = stream as? SCStream { onPreviewStreamEnded?(stream) }
        let metric = RequestDiagnostics.metrics?.start(.sharingStreamStop)
        defer { metric?.end() }
        try await ScreenCaptureReply.stop(stream)
        diagnose(["kind": "window_sharing_stopped", "window": id])
    }

    private func stopStarted(_ stream: any WindowSharingStream, in id: CGWindowID, tracked: Bool) async {
        do {
            if tracked { try await finishRetirement(id, stream: stream) }
            else { try await endStream(stream, in: id) }
        } catch { reportStopFailure(error, in: id) }
    }

    private func reportStopFailure(_ error: Error, in id: CGWindowID) {
        diagnose(["kind": "window_sharing_stop_failed", "window": id, "error": String(describing: error)])
    }

    static func isUserStop(_ error: NSError) -> Bool {
        error.domain == SCStreamErrorDomain && error.code == SCStreamError.Code.userStopped.rawValue
    }

    func previewInterrupted(_ error: NSError) async {
        if Self.isUserStop(error) { await suspendForUserStop() }
    }

    private func suspendForUserStop() async {
        guard !stoppedByUser else { return }
        stoppedByUser = true
        _ = onPickerPreparationInterrupted?(nil, Self.userStopFailure)
        onUserStop?()
        await drain(from: .user)
    }

    nonisolated func stream(
        _ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType
    ) {}

    nonisolated func stream(_ stream: SCStream, didStopWithError error: Error) {
        Task { @MainActor in await self.streamStopped(stream, with: error) }
    }

    func streamStopped(_ stream: any WindowSharingStream, with error: Error) async {
        let owned = starts.ended(stream)
        guard let (id, entry) = windows.first(where: { $0.value.stream === stream }) else {
            if owned, Self.isUserStop(error as NSError) { await suspendForUserStop() }
            return
        }
        removeWindow(id)
        let nsError = error as NSError
        let userStopped = Self.isUserStop(nsError)
        if let selected = entry.picker {
            pickerAuthorizations.revoke(selected.grant)
            selected.frames.stop()
            // The session's user-stop callback closes the viewer after blocking new captures.
            if !userStopped || closing { onPreviewStreamEnded?(selected.stream) }
        }
        // The closing session owns cleanup. Retain an exact user-stop receipt
        // even when stopCapture reports it before the delegate returns.
        let closingStream = closing && entry.stopping
        if closingStream && !userStopped { return }
        if !closingStream { entry.state.interruption = nsError }
        diagnose([
            "kind": "window_sharing_interrupted", "window": id, "error": nsError.localizedDescription,
            "code": nsError.code, "userStopped": userStopped
        ])
        if userStopped && !closingStream {
            await suspendForUserStop()
        } else if !userStopped, pickerOnly, entry.started, !entry.stopping,
            onPickerPreparationInterrupted?(id, nsError) == true {
            await discardPickerStreams()
        }
    }
}
