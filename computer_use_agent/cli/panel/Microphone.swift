// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AVFoundation

/// The tap owns its source buffers only for the duration of its callback.
/// Convert synchronously there, then let the main actor drain whole chunks.
final class MicrophonePCM {
    private let lock = NSLock()
    private let converter: AVAudioConverter
    private let output: AVAudioPCMBuffer
    private var pending = Data()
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

    func append(_ input: AVAudioPCMBuffer) {
        lock.withLock {
            guard !finished, !failed else { return }
            guard input.format == converter.inputFormat else {
                failed = true
                return
            }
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
            let chunk = Self.takeChunk(&available)
            deliver(chunk, Self.level(chunk))
        }
    }

    func pop() throws -> (Data, Float)? {
        let chunk: Data? = try lock.withLock {
            if failed { throw Failure.conversion }
            guard !pending.isEmpty, finished || pending.count >= Self.chunkBytes else { return nil }
            return Self.takeChunk(&pending)
        }
        guard let chunk else { return nil }
        return (chunk, Self.level(chunk))
    }

    private static func takeChunk(_ data: inout Data) -> Data {
        let chunk = Data(data.prefix(chunkBytes))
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
    private var request: UUID?
    private var recording: Capture?

    init(
        requestAccess: @escaping (@escaping @Sendable (Bool) -> Void) -> Void = {
            AVCaptureDevice.requestAccess(for: .audio, completionHandler: $0)
        }
    ) { self.requestAccess = requestAccess }

    func start(
        onChunk: @escaping (Data, Float) -> Void, onError: @escaping (String) -> Void, onReady: @escaping () -> Void
    ) {
        guard request == nil, recording == nil else { return }
        let id = UUID()
        request = id
        requestAccess { [weak self] granted in
            DispatchQueue.main.async { [weak self] in
                guard let self, self.request == id else { return }
                self.request = nil
                guard granted else {
                    onError("未获麦克风权限，请在系统设置的“隐私与安全性”中允许访问麦克风。")
                    return
                }
                guard let capture = Capture(onChunk: onChunk, onError: onError) else {
                    onError("没有可用的麦克风，请检查声音输入设备。")
                    return
                }
                self.recording = capture
                do {
                    try capture.start { [weak self, weak capture] failure in
                        guard let self, let capture, self.recording === capture else { return }
                        if let failure { self.fail(failure) } else { self.drain(capture) }
                    }
                    onReady()
                } catch { self.fail("无法启动麦克风，请检查声音输入设备。") }
            }
        }
    }

    func flushAvailable() {
        guard let capture = recording else { return }
        do {
            try capture.pcm.flushAvailable { data, level in
                guard recording === capture else { return }
                capture.onChunk(data, level)
            }
        } catch { fail("无法处理麦克风音频。") }
    }

    func stop() {
        request = nil
        guard let capture = recording else { return }
        recording = nil
        capture.stop()
        do {
            try capture.pcm.finish()
            while recording == nil, request == nil, let (data, level) = try capture.pcm.pop() {
                capture.onChunk(data, level)
            }
        } catch { capture.onError("无法处理麦克风音频。") }
    }

    private func drain(_ capture: Capture) {
        do {
            while recording === capture, let (data, level) = try capture.pcm.pop() { capture.onChunk(data, level) }
        } catch { fail("无法处理麦克风音频。") }
    }

    private func fail(_ message: String) {
        guard let capture = recording else { return }
        recording = nil
        capture.stop()
        capture.onError(message)
    }

    private final class Capture {
        let onChunk: (Data, Float) -> Void
        let onError: (String) -> Void
        let pcm: MicrophonePCM
        private let engine = AVAudioEngine()
        private var observer: NSObjectProtocol?

        init?(onChunk: @escaping (Data, Float) -> Void, onError: @escaping (String) -> Void) {
            let input = engine.inputNode
            let hardware = input.inputFormat(forBus: 0)
            guard hardware.channelCount > 0, hardware.sampleRate > 0,
                let pcm = MicrophonePCM(input.outputFormat(forBus: 0))
            else { return nil }
            self.pcm = pcm
            self.onChunk = onChunk
            self.onError = onError
        }

        func start(signal: @escaping @MainActor (String?) -> Void) throws {
            let node = engine.inputNode
            let format = node.outputFormat(forBus: 0)
            let frames = AVAudioFrameCount(format.sampleRate / 10)
            node.installTap(onBus: 0, bufferSize: frames, format: format) { [pcm] buffer, _ in
                pcm.append(buffer)
                DispatchQueue.main.async { signal(nil) }
            }
            observer = NotificationCenter.default.addObserver(
                forName: .AVAudioEngineConfigurationChange, object: engine, queue: nil
            ) { _ in
                // AVAudioEngine must not be stopped on its configuration notification thread.
                DispatchQueue.main.async { signal("录音设备已变化，请重新开始录音。") }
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
