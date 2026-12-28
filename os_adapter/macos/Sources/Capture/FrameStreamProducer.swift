// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreMedia
import CoreVideo
import CryptoKit
import Darwin
import FrameRingBridge
@preconcurrency import ScreenCaptureKit

/// Display callbacks, frame publication, reads of retained pixels and invalidation
/// are serialized on the capture queue. Only the producer unlinks the mapping.
final class FrameStreamProducer: NSObject, SCStreamOutput, SCStreamDelegate, @unchecked Sendable {
    let width: Int
    let height: Int
    let name: String
    let key: FrameStreamTarget.Key
    private let queue = DispatchQueue(label: "computer-use.frame-stream")
    private let mapping: UnsafeMutableRawPointer
    private let size: Int
    private let fd: Int32
    private let shmName: String
    private let crop: CGRect?
    private let scale: CGSize
    private var frame: CGRect
    private var stream: SCStream?
    private var previous: Data?
    private var seq: UInt64 = 0
    private var confirmed: UInt64 = 0
    private var timing: WindowPixels.StreamTiming
    private var ended = false
    private var released = false
    private let slots = 3
    private let slotBytes: Int
    private let stride: Int
    private var geometryVersion: UInt64 = 2
    private var timer: DispatchSourceTimer?
    private let frames = WindowStreamFrames()
    private var previews = [UUID: WindowPreviewDelivery]()
    @MainActor private var retired = [UUID: (Bool) -> Void]()
    @MainActor private let rendering = FrameRendering()
    @MainActor private var scaled: (sequence: UInt64, image: CGImage)?
    @MainActor private var fps: Int
    @MainActor private let filter: SCContentFilter
    @MainActor private var pulse: Task<Void, Never>?
    @MainActor private var probe: Task<Void, Error>?
    @MainActor var interrupted: ((NSError) -> Void)?

    @MainActor init(target: FrameStreamTarget, name: String, fps: Int) throws {
        self.width = target.width
        self.height = target.height
        self.key = target.key
        self.frame = target.frame
        self.scale = target.scale
        self.fps = fps
        self.filter = target.filter
        self.crop = target.key.crop
        self.stride = width * 4
        self.slotBytes = 160 + stride * height
        self.size = 256 + slotBytes * slots
        let opened = try NativeFrameRing.open(name: name, size: size)
        self.mapping = opened.mapping
        self.fd = opened.fd
        self.shmName = opened.name
        let logicalName = String(opened.name.dropFirst())
        self.name = logicalName
        // Match FrameRing.generation without exposing the shared-memory capability.
        let digest = SHA256.hash(data: Data(logicalName.utf8))
        self.timing = WindowPixels.StreamTiming(generation: digest.map { String(format: "%02x", $0) }.joined())
        super.init()
        writeHeader(kind: key.kind, windowID: key.process == nil ? 0 : UInt64(key.id),
                    pid: UInt32(key.process?.pid ?? 0), origin: target.frame.origin, scale: scale, crop: crop)
        mapping.storeBytes(of: geometryVersion, toByteOffset: 128, as: UInt64.self)
        mapping.storeBytes(of: getpid(), toByteOffset: 136, as: pid_t.self)
    }

    @MainActor private func configuration(_ fps: Int) -> SCStreamConfiguration {
        let config = SCStreamConfiguration()
        config.width = key.width
        config.height = key.height
        config.minimumFrameInterval = CMTime(value: 1, timescale: CMTimeScale(fps))
        config.queueDepth = 3
        config.showsCursor = false
        config.capturesAudio = false
        config.pixelFormat = kCVPixelFormatType_32BGRA
        if key.process != nil {
            config.scalesToFit = true
            config.ignoreShadowsSingleWindow = true
            config.ignoreGlobalClipSingleWindow = true
            if #available(macOS 14.2, *) { config.includeChildWindows = false }
        }
        return config
    }

    @MainActor func start() async throws {
        let active = SCStream(filter: filter, configuration: configuration(fps), delegate: self)
        let starts = ScreenCaptureReply.Starts()
        do {
            try active.addStreamOutput(self, type: .screen, sampleHandlerQueue: queue)
            try await starts.start(active)
            guard available else {
                try? await ScreenCaptureReply.stopOwned(active)
                throw FrameStreamTarget.stale
            }
            stream = active
            if key.process != nil {
                // A moving but otherwise static window may never emit new pixels.
                let timer = DispatchSource.makeTimerSource(queue: queue)
                timer.schedule(deadline: .now(), repeating: .milliseconds(100), leeway: .milliseconds(10))
                timer.setEventHandler { [weak self] in self?.checkWindow() }
                self.timer = timer
                timer.resume()
            }
            diagnose(["kind": "frame_stream_started", "servicePID": getpid(), "window": key.id])
        } catch {
            _ = await starts.finish()
            release()
            throw error
        }
    }

    @MainActor func setRate(_ rate: Int) async throws {
        guard fps != rate, let stream else { return }
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 1)
        let _: Bool = try await CaptureReply.wait(until: deadline) { reply in
            stream.updateConfiguration(configuration(rate)) { error in reply(error == nil ? true : nil, error) }
        }
        fps = rate
    }

    @MainActor func stop() async {
        scaled = nil
        pulse?.cancel()
        probe?.cancel()
        timer?.cancel()
        timer = nil
        let current = stream
        stream = nil
        release()
        if let current {
            do { try await ScreenCaptureReply.stopOwned(current) }
            catch { diagnose(["kind": "frame_stream_stop_failed", "servicePID": getpid()]) }
            diagnose(["kind": "frame_stream_stopped", "servicePID": getpid(), "window": key.id])
        }
    }

    var available: Bool { queue.sync { !ended } }

    private func invalidate(_ flags: UInt32) {
        guard !ended else { return }
        ended = true
        confirmed = 0
        mapping.storeBytes(of: flags, toByteOffset: 76, as: UInt32.self)
        previous = nil
        frames.stop()
        for output in previews.values { output.offer(.stopped, pixels: nil) }
        let retire = !released
        Task { @MainActor in
            for complete in self.retired.values { complete(flags == 2) }
            self.retired.removeAll()
            if retire { await self.stop() }
        }
    }

    private func release() {
        let shouldUnmap = queue.sync {
            guard !released else { return false }
            released = true
            invalidate(1)
            return true
        }
        guard shouldUnmap else { return }
        munmap(mapping, size)
        close(fd)
        shm_unlink(shmName)
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        queue.async {
            Task { @MainActor in self.interrupted?(error as NSError) }
            self.invalidate(3)
        }
    }

    @MainActor func attach(_ output: WindowPreviewDelivery, id: UUID, retired: @escaping (Bool) -> Void) {
        self.retired[id] = retired
        let active = queue.sync {
            guard !ended else { return false }
            previews[id] = output
            if previous != nil, let sample = frames.snapshot() { output.offer(.complete, pixels: sample.pixels) }
            return true
        }
        if !active { self.retired.removeValue(forKey: id)?(false) }
    }

    @MainActor func detach(_ id: UUID) {
        retired.removeValue(forKey: id)
        _ = queue.sync { previews.removeValue(forKey: id) }
    }

    private func checkWindow() {
        guard !ended, let owner = key.process else { return }
        switch WindowServerInfo.read(key.id) {
        case .unavailable:
            clearSample()
        case .absent:
            invalidate(1)
        case .present(let row):
            guard (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == owner.pid,
                  NativeProcessIdentity.read(owner.pid) == owner else { invalidate(1); return }
            guard let data = row[kCGWindowBounds as String] as? [String: Any],
                  let bounds = CGRect(dictionaryRepresentation: data as CFDictionary) else { clearSample(); return }
            guard bounds.size == frame.size else { invalidate(2); return }
            guard bounds.origin != frame.origin else { return }
            mapping.storeBytes(of: geometryVersion + 1, toByteOffset: 128, as: UInt64.self)
            CUFrameRingFence()
            frame = bounds
            let x = bounds.minX + (crop?.minX ?? 0) / scale.width
            let y = bounds.minY + (crop?.minY ?? 0) / scale.height
            mapping.storeBytes(of: Double(x), toByteOffset: 80, as: Double.self)
            mapping.storeBytes(of: Double(y), toByteOffset: 88, as: Double.self)
            geometryVersion += 2
            CUFrameRingFence()
            mapping.storeBytes(of: geometryVersion, toByteOffset: 128, as: UInt64.self)
        }
    }

    private func clearSample() {
        guard !ended, previous != nil else { return }
        confirmed = 0
        mapping.storeBytes(of: UInt64(0), toByteOffset: 32, as: UInt64.self)
        mapping.storeBytes(of: UInt64(0), toByteOffset: 40, as: UInt64.self)
        previous = nil
        for output in previews.values { output.offer(.blank, pixels: nil) }
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen, !ended else { return }
        frames.record(sample)
        publishLatest()
    }

    private func publishLatest() {
        guard !ended else { return }
        guard let snapshot = frames.snapshot() else { clearSample(); return }
        guard snapshot.displayedAt > confirmed else { return }
        let pixels = snapshot.pixels
        guard CVPixelBufferGetPixelFormatType(pixels) == kCVPixelFormatType_32BGRA,
              CVPixelBufferGetWidth(pixels) == key.width, CVPixelBufferGetHeight(pixels) == key.height
        else { invalidate(2); return }
        if let process = key.process {
            let expected = WindowGeometry.WindowMapping(id: key.id, pid: process.pid, frame: frame, title: nil,
                                                         width: key.width, height: key.height)
            guard snapshot.geometry.matches(expected, width: key.width, height: key.height)
            else { invalidate(2); return }
        }
        if snapshot.idle && previous != nil {
            confirm(snapshot.displayedAt)
            return
        }
        guard let packed = changedPixels(pixels) else {
            if previous != nil { confirm(snapshot.displayedAt) }
            return
        }
        publish(packed, at: snapshot.displayedAt)
        if crop == nil, !previews.isEmpty {
            for output in previews.values { output.offer(.complete, pixels: pixels) }
        }
    }

    private func changedPixels(_ pixels: CVPixelBuffer) -> Data? {
        guard CVPixelBufferLockBaseAddress(pixels, .readOnly) == kCVReturnSuccess else {
            clearSample()
            return nil
        }
        defer { CVPixelBufferUnlockBaseAddress(pixels, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(pixels) else { clearSample(); return nil }
        let rowBytes = CVPixelBufferGetBytesPerRow(pixels)
        let originX = Int(crop?.origin.x ?? 0)
        let originY = Int(crop?.origin.y ?? 0)
        let start = base.advanced(by: originY * rowBytes + originX * 4)
        if let previous, previous.withUnsafeBytes({ old -> Bool in
            guard let old = old.baseAddress else { return false }
            for y in 0..<height where memcmp(old + y * stride, start + y * rowBytes, stride) != 0 { return false }
            return true
        }) { return nil }
        var data = Data(count: stride * height)
        data.withUnsafeMutableBytes { destination in
            guard let out = destination.baseAddress else { return }
            for row in 0..<height { memcpy(out + row * stride, start + row * rowBytes, stride) }
        }
        return data
    }

    static func nanoseconds(_ mach: UInt64) -> UInt64 {
        var units = mach_timebase_info_data_t()
        mach_timebase_info(&units)
        let denominator = UInt64(units.denom)
        return mach / denominator * UInt64(units.numer) + mach % denominator * UInt64(units.numer) / denominator
    }

    static func wallNanoseconds(_ ns: UInt64) -> Int64 {
        Int64(Date().timeIntervalSince1970 * 1_000_000_000) - Int64(nanoseconds(mach_absolute_time())) + Int64(ns)
    }

    /// Public V1 timestamps remain wall clock seconds. Freshness uses only the
    /// display server's host clock, never the time of a copy or a poll.
    private func confirm(_ time: UInt64, captureStamp: Int64? = nil) {
        confirmed = time
        let ns = Self.nanoseconds(time)
        timing.confirmedNs = captureStamp ?? Self.wallNanoseconds(ns)
        timing.confirmedMonotonicNs = ns
        mapping.storeBytes(of: UInt64(0), toByteOffset: 40, as: UInt64.self)
        CUFrameRingFence()
        if let captureStamp {
            timing.capturedNs = captureStamp
            timing.capturedMonotonicNs = ns
            mapping.storeBytes(of: ns, toByteOffset: 144, as: UInt64.self)
        }
        mapping.storeBytes(of: timing.confirmedNs, toByteOffset: 48, as: Int64.self)
        mapping.storeBytes(of: ns, toByteOffset: 120, as: UInt64.self)
        CUFrameRingFence()
        mapping.storeBytes(of: seq, toByteOffset: 40, as: UInt64.self)
    }

    private func publish(_ pixels: Data, at time: UInt64) {
        let stamp = Self.wallNanoseconds(Self.nanoseconds(time))
        let dirty = dirtyRect(previous, pixels)
        seq += 1
        let index = Int((seq - 1) % UInt64(slots))
        let offset = 256 + index * slotBytes
        mapping.storeBytes(of: UInt64(1), toByteOffset: offset, as: UInt64.self)
        CUFrameRingFence()
        mapping.storeBytes(of: seq, toByteOffset: offset + 8, as: UInt64.self)
        mapping.storeBytes(of: stamp, toByteOffset: offset + 16, as: Int64.self)
        mapping.storeBytes(of: UInt32(1), toByteOffset: offset + 24, as: UInt32.self)
        mapping.storeBytes(of: UInt32(1), toByteOffset: offset + 28, as: UInt32.self)
        mapping.storeBytes(of: Int32(dirty.0), toByteOffset: offset + 32, as: Int32.self)
        mapping.storeBytes(of: Int32(dirty.1), toByteOffset: offset + 36, as: Int32.self)
        mapping.storeBytes(of: Int32(dirty.2), toByteOffset: offset + 40, as: Int32.self)
        mapping.storeBytes(of: Int32(dirty.3), toByteOffset: offset + 44, as: Int32.self)
        pixels.withUnsafeBytes { source in
            if let base = source.baseAddress {
                memcpy(mapping.advanced(by: offset + 160), base, pixels.count)
            }
        }
        CUFrameRingFence()
        mapping.storeBytes(of: UInt64(2), toByteOffset: offset, as: UInt64.self)
        mapping.storeBytes(of: seq, toByteOffset: 56, as: UInt64.self)
        confirm(time, captureStamp: stamp)
        CUFrameRingFence()
        mapping.storeBytes(of: seq, toByteOffset: 32, as: UInt64.self)
        previous = pixels
    }

    private func writeHeader(
        kind: String, windowID: UInt64, pid: UInt32, origin: CGPoint, scale: CGSize, crop: CGRect?
    ) {
        mapping.initializeMemory(as: UInt8.self, repeating: 0, count: 256)
        let code: UInt32 = kind == "desktop" ? 1 : kind == "app" ? 2 : kind == "window" ? 3 : 4
        mapping.storeBytes(of: UInt32(0x31465543), toByteOffset: 0, as: UInt32.self)
        mapping.storeBytes(of: UInt32(1), toByteOffset: 4, as: UInt32.self)
        mapping.storeBytes(of: UInt32(width), toByteOffset: 8, as: UInt32.self)
        mapping.storeBytes(of: UInt32(height), toByteOffset: 12, as: UInt32.self)
        mapping.storeBytes(of: UInt32(stride), toByteOffset: 16, as: UInt32.self)
        mapping.storeBytes(of: UInt32(slots), toByteOffset: 20, as: UInt32.self)
        mapping.storeBytes(of: UInt32(1), toByteOffset: 24, as: UInt32.self)
        mapping.storeBytes(of: code, toByteOffset: 28, as: UInt32.self)
        mapping.storeBytes(of: windowID, toByteOffset: 64, as: UInt64.self)
        mapping.storeBytes(of: pid, toByteOffset: 72, as: UInt32.self)
        let originX = origin.x + (crop?.origin.x ?? 0) / max(scale.width, 1)
        let originY = origin.y + (crop?.origin.y ?? 0) / max(scale.height, 1)
        mapping.storeBytes(of: Double(originX), toByteOffset: 80, as: Double.self)
        mapping.storeBytes(of: Double(originY), toByteOffset: 88, as: Double.self)
        mapping.storeBytes(of: Double(scale.width), toByteOffset: 96, as: Double.self)
        mapping.storeBytes(of: Double(scale.height), toByteOffset: 104, as: Double.self)
        mapping.storeBytes(of: UInt32(slotBytes), toByteOffset: 112, as: UInt32.self)
        mapping.storeBytes(of: UInt32(160), toByteOffset: 116, as: UInt32.self)
    }

    private func dirtyRect(_ previous: Data?, _ current: Data) -> (Int, Int, Int, Int) {
        guard let previous, previous.count == current.count else { return (0, 0, width, height) }
        var left = width, top = height, right = 0, bottom = 0
        previous.withUnsafeBytes { old in
            current.withUnsafeBytes { new in
                guard let a = old.baseAddress?.assumingMemoryBound(to: UInt8.self),
                      let b = new.baseAddress?.assumingMemoryBound(to: UInt8.self)
                else { return }
                for y in 0..<height {
                    let row = y * stride
                    guard memcmp(a + row, b + row, stride) != 0 else { continue }
                    top = min(top, y)
                    bottom = y + 1
                    // Only inspect pixels outside the horizontal bounds already found.
                    for x in 0..<left where memcmp(a + row + x * 4, b + row + x * 4, 4) != 0 {
                        left = x
                        break
                    }
                    for x in (right..<width).reversed() where memcmp(a + row + x * 4, b + row + x * 4, 4) != 0 {
                        right = x + 1
                        break
                    }
                }
            }
        }
        if right <= left || bottom <= top { return (0, 0, width, height) }
        return (left, top, right - left, bottom - top)
    }

    /// Keep a value copy of the retained Data, never a pointer into a rotating ring.
    private func snapshot(after checkpoint: UInt64, mapping: WindowGeometry.WindowMapping? = nil)
        -> (UInt64, CGImage, WindowPixels.StreamTiming)? {
        let captured = queue.sync { () -> (UInt64, Data, WindowPixels.StreamTiming)? in
            guard !ended, let previous, confirmed >= checkpoint else { return nil }
            if let mapping, frame != mapping.frame || key.id != mapping.id || key.process?.pid != mapping.pid || crop != nil {
                return nil
            }
            return (seq, previous, timing)
        }
        guard let (sequence, data, sample) = captured,
              let provider = CGDataProvider(data: data as CFData),
              let image = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32,
                                  bytesPerRow: stride, space: CGColorSpaceCreateDeviceRGB(),
                                  bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedFirst.rawValue)
                                    .union(.byteOrder32Little),
                                  provider: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
        else { return nil }
        return (sequence, image, sample)
    }

    @MainActor func render(_ params: [String: Any]) throws -> [String: Any] {
        guard let requested = params["sequence"] as? UInt64,
              let (sequence, image, _) = snapshot(after: 0), sequence == requested else { return [:] }
        let result = try rendering.render(image, sequence: sequence, params: params)
        return available ? result : [:]
    }

    /// Reapply the same filter to solicit a frame from a quiet stream. The
    /// configuration callback itself is never evidence that pixels are fresh.
    @MainActor private func requestUpdate() {
        guard let stream, pulse == nil else { return }
        pulse = Task { @MainActor in
            defer { pulse = nil }
            _ = try? await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.12) {
                try await ScreenCaptureReply.update(stream, filter: filter)
            }
        }
    }

    private func confirmedSince(_ checkpoint: UInt64) -> Bool {
        queue.sync { !ended && previous != nil && Self.nanoseconds(confirmed) >= checkpoint }
    }

    // Leave enough time for the driver to return a miss before the client's
    // timeout cancels the request. Other readers can keep awaiting the probe.
    private static var confirmationCutoff: TimeInterval {
        (RequestDiagnostics.deadline ?? .infinity) - 0.020
    }

    /// A latest(confirmed_after:) may follow a static screen without timestamped
    /// idle callbacks. Share one bounded native observation, including its pixels,
    /// with all waiting readers. Never promote a timer or an old sample to "now".
    @MainActor func confirm(after checkpoint: UInt64) async throws -> Bool {
        // Display streams have no process owner. Their filter and optional
        // crop still bind the sample to the original source.
        guard available else { return false }
        if confirmedSince(checkpoint) { return true }
        requestUpdate()
        let until = min(Self.confirmationCutoff, ProcessInfo.processInfo.systemUptime + 0.04)
        while available && ProcessInfo.processInfo.systemUptime < until {
            if confirmedSince(checkpoint) { return true }
            try await Task.sleep(for: .milliseconds(3))
        }
        try RequestDiagnostics.checkCancellation()
        guard available, ProcessInfo.processInfo.systemUptime < Self.confirmationCutoff else { return false }
        if probe == nil {
            probe = Self.startProbe {
                defer { self.probe = nil }
                try await self.sampleSource()
            }
        }
        if let probe { try await Self.waitForProbe(probe) { available } }
        return confirmedSince(checkpoint)
    }

    // The first reader owns its wait, not the shared observation. Later readers
    // may still need this sample after that reader has returned.
    private static let probeTimeout: TimeInterval = 0.18

    @MainActor static func startProbe(_ sample: @escaping @MainActor () async throws -> Void) -> Task<Void, Error> {
        RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + probeTimeout) {
            Task { @MainActor in try await sample() }
        }
    }

    @MainActor static func waitForProbe(_ probe: Task<Void, Error>, active: () -> Bool) async throws {
        do {
            let limit = min(confirmationCutoff, ProcessInfo.processInfo.systemUptime + probeTimeout)
            let _: Bool = try await CaptureReply.wait(until: limit) { reply in
                Task { @MainActor in
                    do {
                        try await probe.value
                        reply(true, nil)
                    } catch { reply(nil, error) }
                }
            }
        } catch is RequestDeadlineExceeded {
            try RequestDiagnostics.checkCancellation()
        } catch is CancellationError {
            // Retiring a producer cancels its shared probe. Keep the reader's own
            // cancellation and deadline, then let it observe the terminal ring flag.
            try RequestDiagnostics.checkCancellation()
            if active() { throw CancellationError() }
        }
    }

    @MainActor private func sampleSource() async throws {
        let limit = RequestDiagnostics.deadline ?? ProcessInfo.processInfo.systemUptime + Self.probeTimeout
        let options = configuration(fps)
        diagnose(["kind": "frame_stream_probe", "window": key.id])
        let began = mach_absolute_time()
        let sample: CMSampleBuffer = try await CaptureReply.wait(until: limit) { reply in
            SCScreenshotManager.captureSampleBuffer(contentFilter: filter, configuration: options,
                                                    completionHandler: reply)
        }
        try RequestDiagnostics.checkCancellation()
        guard sample.isValid, let pixels = sample.imageBuffer else { return }
        let info = (CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: false)
                    as? [[SCStreamFrameInfo: Any]])?.first ?? [:]
        if let status = info[.status] as? Int, status != SCFrameStatus.complete.rawValue,
           status != SCFrameStatus.started.rawValue { return }
        // A one-shot without a timestamp was requested after 'began'. For a
        // timestamped sample honor its own display time, including a late reply.
        let stamp = info[.displayTime] as? UInt64 ?? began
        queue.sync {
            checkWindow()
            guard !ended, stamp > confirmed else { return }
            let geometry: WindowStreamFrames.Geometry
            if let evidence = WindowStreamFrames.Geometry(attachments: info) {
                geometry = evidence
            } else {
                guard info[.contentRect] == nil, info[.contentScale] == nil, info[.scaleFactor] == nil,
                      let exact = frames.snapshot()?.geometry else { return }
                geometry = exact
            }
            frames.record(status: .complete, displayedAt: stamp, geometry: .observed(geometry), pixels: pixels)
            publishLatest()
        }
    }

    @MainActor func windowPixels(_ mapping: WindowGeometry.WindowMapping, after checkpoint: UInt64)
        async throws -> WindowPixels? {
        let now = ProcessInfo.processInfo.systemUptime
        let cutoff = min(RequestDiagnostics.deadline ?? .infinity,
                         RequestDiagnostics.observationBudget?.collectionDeadline ?? .infinity)
        let end = min(now + 0.045, now + max(0, (cutoff - now) * 0.25))
        if !confirmedSince(Self.nanoseconds(checkpoint)) { requestUpdate() }
        while available {
            try RequestDiagnostics.checkObservationBudget()
            if let (sequence, image, sample) = snapshot(after: checkpoint, mapping: mapping) {
                guard NativeProcessIdentity.read(mapping.pid) == key.process,
                      mapping.width <= width, mapping.height <= height else { return nil }
                // Reuse scaled pixels only. An idle confirmation can advance on the same sequence.
                if let scaled, scaled.sequence == sequence, scaled.image.width == mapping.width,
                   scaled.image.height == mapping.height {
                    return WindowPixels(scaled.image, sequence: sequence, rendering: rendering, timing: sample)
                }
                if mapping.width == width && mapping.height == height {
                    return WindowPixels(image, sequence: sequence, rendering: rendering, timing: sample)
                }
                guard let context = CGContext(data: nil, width: mapping.width, height: mapping.height, bitsPerComponent: 8,
                                              bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                                              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return nil }
                context.interpolationQuality = .high
                context.draw(image, in: CGRect(x: 0, y: 0, width: mapping.width, height: mapping.height))
                guard let image = context.makeImage() else { return nil }
                scaled = (sequence, image)
                return WindowPixels(image, sequence: sequence, rendering: rendering, timing: sample)
            }
            guard end > ProcessInfo.processInfo.systemUptime else { break }
            try await Task.sleep(for: .milliseconds(5))
        }
        return nil
    }
}
enum NativeFrameRing {
    static func open(name: String, size: Int) throws -> (fd: Int32, mapping: UnsafeMutableRawPointer, name: String) {
        // Python's SharedMemory opens the POSIX name with a leading slash.
        let path = name.hasPrefix("/") ? name : "/" + name
        let fd = path.withCString { CUCreateFrameRing($0) }
        guard fd >= 0 else {
            throw DriverError("frame ring could not be created", code: .desktopUnavailable)
        }
        guard ftruncate(fd, off_t(size)) == 0,
              let mapping = mmap(nil, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0),
              mapping != MAP_FAILED else {
            close(fd)
            shm_unlink(path)
            throw DriverError("frame ring could not be mapped", code: .desktopUnavailable)
        }
        return (fd, mapping, path)
    }
}
