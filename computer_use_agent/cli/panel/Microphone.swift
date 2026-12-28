// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AVFoundation

/// The tap owns its source buffers only for the duration of its callback.
/// Convert synchronously there, then let the main actor drain whole chunks.
final class MicrophonePCM {
    private let lock = NSLock()
    private let converter: AVAudioConverter
    private let output: AVAudioPCMBuffer
    private var pending = Data()
    // Convert the tap clock once. The UI can drain several 100 ms chunks in a single callback.
    private var origin: TimeInterval?
    private var deliveredBytes = 0
    private(set) var capturedAt: TimeInterval?
    private var finished = false
    private var failed = false
    private static let chunkFrames = 1600
    private static let chunkBytes = chunkFrames * MemoryLayout<Int16>.size
    static let format = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000, channels: 1, interleaved: true)

    enum Failure: Error { case conversion }

    init?(_ format: AVAudioFormat) {
        guard format.channelCount > 0, format.sampleRate > 0, let target = Self.format,
            let converter = AVAudioConverter(from: format, to: target),
            let output = AVAudioPCMBuffer(pcmFormat: target, frameCapacity: AVAudioFrameCount(Self.chunkFrames))
        else { return nil }
        self.converter = converter
        self.output = output
    }

    func append(_ input: AVAudioPCMBuffer, capturedAt: TimeInterval? = nil) {
        lock.withLock {
            guard !finished, !failed else { return }
            guard input.format == converter.inputFormat else {
                failed = true
                return
            }
            if origin == nil { origin = capturedAt }
            convert(input)
        }
    }

    func finish() throws {
        try lock.withLock {
            if !finished && !failed {
                finished = true
                convert(nil)
            }
            if failed { throw Failure.conversion }
        }
    }

    // Overfeeding a converter request can leave the rest of the tap buffered
    // until the next tap, even after the converter reports inputRanDry.
    private static func portion(_ input: AVAudioPCMBuffer, offset: AVAudioFrameCount, count: AVAudioFrameCount)
        -> AVAudioPCMBuffer?
    {
        if count == input.frameLength { return input }
        guard let part = AVAudioPCMBuffer(pcmFormat: input.format, frameCapacity: count) else { return nil }
        let stride = Int(input.format.streamDescription.pointee.mBytesPerFrame)
        let source = UnsafeMutableAudioBufferListPointer(input.mutableAudioBufferList)
        let target = UnsafeMutableAudioBufferListPointer(part.mutableAudioBufferList)
        for (src, dst) in zip(source, target) {
            guard let from = src.mData, let to = dst.mData else { return nil }
            to.copyMemory(from: from.advanced(by: Int(offset) * stride), byteCount: Int(count) * stride)
        }
        part.frameLength = count
        return part
    }

    private func convert(_ input: AVAudioPCMBuffer?) {
        var offset: AVAudioFrameCount = 0
        while true {
            var error: NSError?
            output.frameLength = 0
            let result = converter.convert(to: output, error: &error) { requested, status in
                guard let input else {
                    status.pointee = .endOfStream
                    return nil
                }
                guard offset < input.frameLength else {
                    status.pointee = .noDataNow
                    return nil
                }
                let count = min(requested, input.frameLength - offset)
                guard let part = Self.portion(input, offset: offset, count: count) else {
                    self.failed = true
                    status.pointee = .noDataNow
                    return nil
                }
                offset += count
                status.pointee = .haveData
                return part
            }
            guard result != .error, let samples = output.int16ChannelData else {
                failed = true
                return
            }
            pending.append(Data(buffer: UnsafeBufferPointer(start: samples[0], count: Int(output.frameLength))))
            guard result == .haveData, output.frameLength > 0 else { return }
        }
    }

    func flushAvailable(_ deliver: (Data, Float) -> Void) throws {
        // Detach only the converted bytes at this boundary. The tap can keep
        // filling the next phrase while the main actor delivers this one.
        var available = try lock.withLock {
            if failed { throw Failure.conversion }
            let bytes = pending
            pending = Data()
            return bytes
        }
        while !available.isEmpty {
            let chunk = takeChunk(&available)
            deliver(chunk, Self.level(chunk))
        }
    }

    func pop() throws -> (Data, Float)? {
        let chunk: Data? = try lock.withLock {
            if failed { throw Failure.conversion }
            guard !pending.isEmpty, finished || pending.count >= Self.chunkBytes else { return nil }
            return takeChunk(&pending)
        }
        guard let chunk else { return nil }
        return (chunk, Self.level(chunk))
    }

    private func takeChunk(_ data: inout Data) -> Data {
        let chunk = Data(data.prefix(Self.chunkBytes))
        capturedAt = origin.map { $0 + Double(deliveredBytes) / 32000 }
        deliveredBytes += chunk.count
        data.removeFirst(chunk.count)
        return chunk
    }

    private static func level(_ chunk: Data) -> Float {
        let power = chunk.withUnsafeBytes { bytes in
            bytes.bindMemory(to: Int16.self).reduce(0.0) { sum, sample in
                let amplitude = Double(sample) / 32768
                return sum + amplitude * amplitude
            }
        }
        return Float(sqrt(power / Double(chunk.count / MemoryLayout<Int16>.size)))
    }
}

/// Owns one permission request or recording. No access is requested at panel launch.
@MainActor final class Microphone {
    private let requestAccess: (@escaping @Sendable (Bool) -> Void) -> Void
    private var recording: Recording?
    var capturedAt: TimeInterval? { recording?.capture?.pcm.capturedAt }

    // One user gesture can outlive several short-lived hardware configurations.
    @MainActor private final class Recording {
        let onChunk: (Data, Float) -> Void
        let onError: (String) -> Void
        var onReady: (() -> Void)?
        var capture: Capture?
        var retries = 0

        init(
            onChunk: @escaping (Data, Float) -> Void, onError: @escaping (String) -> Void, onReady: @escaping () -> Void
        ) {
            self.onChunk = onChunk
            self.onError = onError
            self.onReady = onReady
        }
    }

    init(
        requestAccess: @escaping (@escaping @Sendable (Bool) -> Void) -> Void = {
            AVCaptureDevice.requestAccess(for: .audio, completionHandler: $0)
        }
    ) { self.requestAccess = requestAccess }

    func start(
        onChunk: @escaping (Data, Float) -> Void, onError: @escaping (String) -> Void, onReady: @escaping () -> Void
    ) {
        guard recording == nil else { return }
        let session = Recording(onChunk: onChunk, onError: onError, onReady: onReady)
        recording = session
        requestAccess { [weak self, weak session] granted in
            DispatchQueue.main.async { [weak self, weak session] in
                guard let self, let session, self.recording === session else { return }
                guard granted else {
                    self.fail("未获麦克风权限，请在系统设置的“隐私与安全性”中允许访问麦克风。")
                    return
                }
                self.open(session)
            }
        }
    }

    private func open(_ session: Recording) {
        guard let capture = Capture() else {
            retry(session, failure: "没有可用的麦克风，请检查声音输入设备。")
            return
        }
        session.capture = capture
        do {
            try capture.start { [weak self, weak capture] event in
                guard let self, let capture, let current = self.recording, current.capture === capture else { return }
                switch event {
                case .configurationChanged: self.retry(current, failure: "录音设备已变化，请重新开始录音。")
                case .audio:
                    // Engine startup can succeed just before Bluetooth switches to hands-free audio.
                    // Wait for actual samples before opening a speech recognition task.
                    guard capture.isRunning else { return }
                    let ready = current.onReady
                    current.onReady = nil
                    ready?()
                    self.drain(capture, into: current)
                }
            }
        } catch {
            retry(session, failure: "无法启动麦克风，请检查声音输入设备。")
            return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self, weak capture] in
            guard let self, let capture, let current = self.recording, current.capture === capture,
                current.onReady != nil
            else { return }
            self.retry(current, failure: "未收到麦克风音频，请检查声音输入设备。")
        }
    }

    private func retry(_ session: Recording, failure: String) {
        // Only recover during startup. Never splice a new input into a phrase already being transcribed.
        guard session.onReady != nil, session.retries < 3 else { return fail(failure) }
        session.capture?.stop()
        session.capture = nil
        session.retries += 1
        let delay = DispatchTimeInterval.milliseconds(100 * session.retries)
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self, weak session] in
            guard let self, let session, self.recording === session else { return }
            self.open(session)
        }
    }

    func flushAvailable() {
        guard let session = recording, let capture = session.capture else { return }
        do {
            try capture.pcm.flushAvailable { data, level in
                guard recording === session else { return }
                session.onChunk(data, level)
            }
        } catch { fail("无法处理麦克风音频。") }
    }

    func stop() {
        let session = recording
        recording = nil
        guard let session, let capture = session.capture else { return }
        capture.stop()
        // A tap can already contain audio while its first main-queue notification is pending.
        do {
            try capture.pcm.finish()
            while recording == nil, let (data, level) = try capture.pcm.pop() { session.onChunk(data, level) }
        } catch { session.onError("无法处理麦克风音频。") }
    }

    private func drain(_ capture: Capture, into session: Recording) {
        do {
            while recording === session, let (data, level) = try capture.pcm.pop() { session.onChunk(data, level) }
        } catch { fail("无法处理麦克风音频。") }
    }

    private func fail(_ message: String) {
        guard let session = recording else { return }
        recording = nil
        session.capture?.stop()
        session.onError(message)
    }

    private final class Capture {
        enum Event { case audio, configurationChanged }
        let pcm: MicrophonePCM
        var isRunning: Bool { engine.isRunning }
        private let format: AVAudioFormat
        private let engine = AVAudioEngine()
        private var observer: NSObjectProtocol?

        init?() {
            let input = engine.inputNode
            let hardware = input.inputFormat(forBus: 0)
            format = input.outputFormat(forBus: 0)
            guard hardware.channelCount > 0, hardware.sampleRate > 0, let pcm = MicrophonePCM(format) else {
                return nil
            }
            self.pcm = pcm
        }

        func start(signal: @escaping @MainActor (Event) -> Void) throws {
            let node = engine.inputNode
            let frames = AVAudioFrameCount(format.sampleRate / 10)
            // Let the input node supply its native format even if the route changed since initialization.
            node.installTap(onBus: 0, bufferSize: frames, format: nil) { [pcm, format] buffer, time in
                guard buffer.frameLength > 0 else { return }
                guard buffer.format == format else {
                    DispatchQueue.main.async { signal(.configurationChanged) }
                    return
                }
                let start =
                    time.isHostTimeValid
                    ? AVAudioTime.seconds(forHostTime: time.hostTime)
                    : ProcessInfo.processInfo.systemUptime - Double(buffer.frameLength) / format.sampleRate
                pcm.append(buffer, capturedAt: start)
                DispatchQueue.main.async { signal(.audio) }
            }
            observer = NotificationCenter.default.addObserver(
                forName: .AVAudioEngineConfigurationChange, object: engine, queue: nil
            ) { _ in
                // AVAudioEngine must not be stopped on its configuration notification thread.
                DispatchQueue.main.async { signal(.configurationChanged) }
            }
            try engine.start()
        }

        func stop() {
            guard let observer else { return }
            self.observer = nil
            NotificationCenter.default.removeObserver(observer)
            engine.stop()
            engine.inputNode.removeTap(onBus: 0)
        }

        deinit { stop() }
    }
}
