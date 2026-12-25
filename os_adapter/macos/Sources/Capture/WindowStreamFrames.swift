// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import CoreMedia
import CoreVideo
import CryptoKit
import Foundation
import VideoToolbox
@preconcurrency import ScreenCaptureKit

/// One screen-output sink for one owned window stream. WindowSharing owns
/// the SCStream and invalidates its sink when that exact stream retires.
final class WindowStreamFrames: NSObject, SCStreamOutput, SCStreamDelegate, @unchecked Sendable {
    struct Geometry: Equatable {
        let contentRect: CGRect
        let contentScale: CGFloat
        let scaleFactor: CGFloat

        init?(attachments: [SCStreamFrameInfo: Any]) {
            guard let raw = attachments[.contentRect] as? [String: Any],
                let rect = CGRect(dictionaryRepresentation: raw as CFDictionary),
                let contentScale = attachments[.contentScale] as? CGFloat,
                let scaleFactor = attachments[.scaleFactor] as? CGFloat,
                [rect.minX, rect.minY, rect.width, rect.height, contentScale, scaleFactor].allSatisfy(\.isFinite),
                rect.size.width > 0, rect.size.height > 0, contentScale > 0, scaleFactor > 0
            else { return nil }
            contentRect = rect
            self.contentScale = contentScale
            self.scaleFactor = scaleFactor
        }

        func matches(_ mapping: WindowGeometry.WindowMapping, width: Int, height: Int) -> Bool {
            guard width == mapping.width, height == mapping.height, width > 0, height > 0,
                mapping.frame.width.isFinite, mapping.frame.height.isFinite,
                mapping.frame.width > 0, mapping.frame.height > 0
            else { return false }
            // The attachment describes surface points; the pixel buffer and
            // SDK mapping are both in pixels. Require full coverage after
            // allowing only edge quantization, which can differ by half a pixel.
            let pixels = contentRect.applying(CGAffineTransform(scaleX: scaleFactor, y: scaleFactor))
            guard abs(pixels.minX) <= 0.5, abs(pixels.minY) <= 0.5,
                abs(pixels.maxX - CGFloat(width)) <= 0.5, abs(pixels.maxY - CGFloat(height)) <= 0.5
            else { return false }
            let scale = scaleFactor * contentScale
            return abs(mapping.frame.width * scale - pixels.width) <= 1
                && abs(mapping.frame.height * scale - pixels.height) <= 1
        }
    }

    enum GeometryEvidence {
        case observed(Geometry)
        case omitted
        case invalid
    }

    private struct Frame {
        let pixels: CVPixelBuffer
        let geometry: Geometry
        let capturedAt: UInt64
        let capturedWallNs: Int64
        var validThrough: UInt64
        var observedAt: TimeInterval
    }

    // Each read keeps the latest matching frame admitted under its own cutoff.
    // The live stream can continue to record pixels after that cutoff.
    private final class FrameRead {
        let requestedAt: UInt64
        let collectionDeadline: TimeInterval
        let mapping: WindowGeometry.WindowMapping
        var frame: Frame?
        var invalidations = 0

        init(requestedAt: UInt64, collectionDeadline: TimeInterval, mapping: WindowGeometry.WindowMapping) {
            self.requestedAt = requestedAt
            self.collectionDeadline = collectionDeadline
            self.mapping = mapping
        }

        func consider(_ candidate: Frame?) {
            guard let candidate, candidate.validThrough >= requestedAt,
                candidate.geometry.matches(mapping, width: CVPixelBufferGetWidth(candidate.pixels),
                                           height: CVPixelBufferGetHeight(candidate.pixels))
            else {
                if frame != nil { invalidations += 1 }
                frame = nil
                return
            }
            if candidate.observedAt < collectionDeadline { frame = candidate }
        }
    }

    private let generation = SHA256.hash(data: Data(UUID().uuidString.utf8))
        .map { String(format: "%02x", $0) }.joined()
    private let lock = NSLock()
    private let uptime: @Sendable () -> TimeInterval
    private let reportStop: @Sendable (SCStream, Error) -> Void
    private var latest: Frame?
    private var idle = false
    private weak var preview: WindowPreviewDelivery?
    private var reads = [ObjectIdentifier: FrameRead]()
    private var lastDisplayTime: UInt64 = 0
    private var stopped = false
    private var terminalError: Error?

    init(
        uptime: @escaping @Sendable () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        reportStop: @escaping @Sendable (SCStream, Error) -> Void = { _, _ in }
    ) {
        self.uptime = uptime
        self.reportStop = reportStop
    }

    func attachPreview(_ output: WindowPreviewDelivery) {
        lock.withLock {
            preview = output
            if let latest { output.offer(.complete, pixels: latest.pixels) }
        }
    }

    func detachPreview(_ output: WindowPreviewDelivery) {
        lock.withLock { if preview === output { preview = nil } }
    }

    /// Called under the same lock as reading or changing the collection state.
    private func accept(_ frame: Frame?, imageChanged: Bool = true) {
        if let preview, imageChanged, latest != nil || frame != nil {
            preview.offer(frame == nil ? .blank : .complete, pixels: frame?.pixels)
        }
        idle = !imageChanged
        latest = frame
        for read in reads.values { read.consider(frame) }
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType) {
        if type == .screen { record(sampleBuffer) }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        terminate(error) { reportStop(stream, error) }
    }

    func terminate(_ error: Error, report: () -> Void) {
        // The native callback may arrive while the actor is still packing a frame.
        lock.withLock {
            if terminalError == nil { terminalError = error }
            stopped = true
            accept(nil)
        }
        report()
    }

    func checkTerminal() throws {
        if let error = lock.withLock({ terminalError }) { throw error }
    }

    func record(_ sampleBuffer: CMSampleBuffer) {
        guard let attachments = CMSampleBufferGetSampleAttachmentsArray(sampleBuffer, createIfNecessary: false)
                as? [[SCStreamFrameInfo: Any]], let info = attachments.first,
            let rawStatus = info[.status] as? Int, let status = SCFrameStatus(rawValue: rawStatus)
        else {
            lock.withLock { accept(nil) }
            return
        }
        let pixels = CMSampleBufferIsValid(sampleBuffer) ? sampleBuffer.imageBuffer : nil
        let geometry: GeometryEvidence
        if let observed = Geometry(attachments: info) { geometry = .observed(observed) }
        else if info[.contentRect] == nil, info[.contentScale] == nil, info[.scaleFactor] == nil { geometry = .omitted }
        else { geometry = .invalid }
        record(status: status, displayedAt: info[.displayTime] as? UInt64 ?? 0,
               geometry: geometry, pixels: pixels)
    }

    func record(status: SCFrameStatus, displayedAt: UInt64, geometry: GeometryEvidence, pixels: CVPixelBuffer? = nil) {
        lock.withLock {
            guard !stopped else { return }
            if status == .stopped {
                stopped = true
                accept(nil)
                return
            }
            if displayedAt == 0 {
                if status != .idle { accept(nil) }
                return
            }
            guard displayedAt > lastDisplayTime else { return }
            lastDisplayTime = displayedAt
            // ObservationBudget uses system uptime, unlike displayTime, which
            // remains the WindowServer's mach timestamp for ordering samples.
            let observedAt = uptime()
            switch status {
            case .complete, .started:
                if case .observed(let geometry) = geometry, let pixels {
                    let captureTime = FrameStreamProducer.nanoseconds(displayedAt)
                    accept(Frame(pixels: pixels, geometry: geometry, capturedAt: displayedAt,
                                 capturedWallNs: FrameStreamProducer.wallNanoseconds(captureTime),
                                 validThrough: displayedAt, observedAt: observedAt))
                } else { accept(nil) }
            case .idle:
                // Idle means this stream's display did not change. It may omit
                // the geometry, but explicitly conflicting evidence still invalidates the frame.
                var unchanged = latest
                switch geometry {
                case .omitted: break
                case .observed(let geometry):
                    if unchanged?.geometry != geometry { unchanged = nil }
                case .invalid: unchanged = nil
                }
                unchanged?.validThrough = displayedAt
                unchanged?.observedAt = observedAt
                accept(unchanged, imageChanged: unchanged == nil)
            default: accept(nil)
            }
        }
    }

    /// Raw frame consumers share the picker's SCK status, timestamp and geometry rules.
    func snapshot() -> (pixels: CVPixelBuffer, geometry: Geometry, displayedAt: UInt64, idle: Bool)? {
        lock.withLock {
            guard !stopped, let latest else { return nil }
            return (latest.pixels, latest.geometry, latest.validThrough, idle)
        }
    }

    func configurationWillChange(at time: UInt64) {
        lock.withLock {
            accept(nil)
            lastDisplayTime = max(lastDisplayTime, time)
        }
    }

    func stop() {
        lock.withLock {
            stopped = true
            accept(nil)
        }
    }

    @MainActor func image(
        after requestedAt: UInt64? = nil, mapping: WindowGeometry.WindowMapping, check: () throws -> Void,
        waitLimit: Duration = .milliseconds(1200), poll: Duration = .milliseconds(15),
        prepare: (UInt64) async throws -> Void = { _ in }
    ) async throws -> CGImage {
        try await windowPixels(after: requestedAt, mapping: mapping, check: check,
                               waitLimit: waitLimit, poll: poll, prepare: prepare).image
    }

    @MainActor func windowPixels(
        after requestedAt: UInt64? = nil, mapping: WindowGeometry.WindowMapping, check: () throws -> Void,
        waitLimit: Duration = .milliseconds(1200), poll: Duration = .milliseconds(15),
        prepare: (UInt64) async throws -> Void = { _ in }
    ) async throws -> WindowPixels {
        let collectionDeadline = RequestDiagnostics.observationBudget?.collectionDeadline ?? .infinity
        let read = lock.withLock {
            let read = FrameRead(requestedAt: requestedAt ?? mach_absolute_time(),
                                 collectionDeadline: collectionDeadline, mapping: mapping)
            read.consider(latest)
            reads[ObjectIdentifier(read)] = read
            return read
        }
        defer { lock.withLock { _ = reads.removeValue(forKey: ObjectIdentifier(read)) } }
        try RequestDiagnostics.checkCancellation()
        try check()
        try await prepare(read.requestedAt)
        let clock = ContinuousClock(), expires = clock.now.advanced(by: waitLimit)
        while true {
            try RequestDiagnostics.checkCancellation()
            let (closed, frame, invalidations) = lock.withLock { (stopped, read.frame, read.invalidations) }
            if closed {
                try check()
                try checkTerminal()
                throw WindowCapturePending(description: "the window stream's frames were stopped")
            }
            if let frame {
                try check()
                var image: CGImage?
                let status = VTCreateCGImageFromCVPixelBuffer(frame.pixels, options: nil, imageOut: &image)
                try check()
                try RequestDiagnostics.checkCancellation()
                guard lock.withLock({ !stopped && read.invalidations == invalidations }) else {
                    try checkTerminal()
                    throw WindowCapturePending(description: "the admitted window stream frame was invalidated")
                }
                guard status == noErr, let image, image.width == mapping.width, image.height == mapping.height else {
                    throw WindowCapturePending(description: "the exact window stream frame could not be decoded")
                }
                // Idle samples advance confirmation without changing the frame identity.
                let captured = FrameStreamProducer.nanoseconds(frame.capturedAt)
                let confirmed = FrameStreamProducer.nanoseconds(frame.validThrough)
                let epoch = frame.capturedWallNs
                let timing = WindowPixels.StreamTiming(
                    generation: generation, capturedNs: epoch, confirmedNs: epoch + Int64(confirmed - captured),
                    capturedMonotonicNs: captured, confirmedMonotonicNs: confirmed)
                return WindowPixels(image, sequence: frame.capturedAt, timing: timing)
            }
            do { try RequestDiagnostics.checkObservationBudget() }
            catch let error as ObservationBudgetExceeded {
                try check()
                // An on-time callback may have acquired the lock after the read above.
                if lock.withLock({ read.frame != nil }) { continue }
                throw error
            }
            let remaining = clock.now.duration(to: expires)
            guard remaining > .zero else {
                try check()
                throw WindowCapturePending(description: "no recent window stream frame with exact geometry arrived")
            }
            try await Task.sleep(for: min(remaining, poll))
        }
    }
}
