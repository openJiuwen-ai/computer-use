// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AVFoundation
import CoreAudio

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

private extension AVAudioInputNode {
    // Read the device bound to this engine. The system default may already point to another input.
    var inputDevice: (id: AudioDeviceID, name: String)? {
        guard let unit = audioUnit else { return nil }
        var id = AudioDeviceID(kAudioObjectUnknown)
        var size = UInt32(MemoryLayout.size(ofValue: id))
        guard AudioUnitGetProperty(unit, kAudioOutputUnitProperty_CurrentDevice, kAudioUnitScope_Global, 0, &id, &size)
            == noErr, id != kAudioObjectUnknown
        else { return nil }
        var address = AudioObjectPropertyAddress(
            mSelector: kAudioObjectPropertyName, mScope: kAudioObjectPropertyScopeGlobal,
            mElement: kAudioObjectPropertyElementMain)
        var name: Unmanaged<CFString>?
        size = UInt32(MemoryLayout.size(ofValue: name))
        guard AudioObjectGetPropertyData(id, &address, 0, nil, &size, &name) == noErr, let name else {
            return (id, "#\(id)")
        }
        return (id, name.takeRetainedValue() as String)
    }
}

/// Owns one permission request or recording. No access is requested at panel launch.
@MainActor final class Microphone {
    private let requestAccess: (@escaping @Sendable (Bool) -> Void) -> Void
    private var recording: Recording?
    var capturedAt: TimeInterval? { recording?.capture?.pcm.capturedAt }
    var inputKey: String { recording?.capture?.inputKey ?? "" }
    fileprivate var inputName: String { recording?.capture?.inputName ?? "" }
    fileprivate var inUse: Bool { recording != nil }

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
        // Only local dictation and the microphone test need device metadata.
        private lazy var device = engine.inputNode.inputDevice
        var inputName: String { device?.name ?? "" }
        private(set) lazy var inputKey: String = {
            guard let device else { return UUID().uuidString }
            let source = engine.inputNode.inputFormat(forBus: 0).streamDescription.pointee
            return "\(device.id)/\(source.mSampleRate)/\(source.mChannelsPerFrame)/\(source.mFormatID)"
                + "/\(source.mFormatFlags)/\(source.mBitsPerChannel)"
        }()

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

/// The probe shares microphone ownership with dictation, but never opens a recognition stream.
@MainActor final class MicrophoneTest {
    private static let byteCount = 5 * 16000 * MemoryLayout<Int16>.size
    private let microphone: Microphone
    private let gate: (Int, Float) -> Float
    private let send: ([String: Any]) -> Void
    private var capture = ""
    private var audio = Data()
    private var player: AVAudioPlayer?
    var active: Bool { !capture.isEmpty }
    private var recording: Bool { active && audio.count < Self.byteCount }

    init(microphone: Microphone, gate: @escaping (Int, Float) -> Float, send: @escaping ([String: Any]) -> Void) {
        self.microphone = microphone
        self.gate = gate
        self.send = send
    }

    func control(_ action: String, capture key: String) {
        guard !key.isEmpty else { return }
        switch action {
        case "listen":
            guard !active, !microphone.inUse else {
                send(["type": "mic_sample", "capture": key, "error": "请等待任务结束并关麦。"])
                return
            }
            capture = key
            microphone.start(
                onChunk: { [weak self] bytes, level in
                    guard let self, self.capture == key, self.recording else { return }
                    self.accept(bytes, level: level)
                }, onError: { [weak self] message in
                    guard let self, self.capture == key, self.recording else { return }
                    self.fail(message)
                }, onReady: { [weak self] in self?.watchProgress(key) })
        case "replay" where key == capture && !recording: replay()
        case "mute" where key == capture: stop()
        default: break
        }
    }

    // A device can stop delivering audio after startup without announcing a route change.
    private func watchProgress(_ key: String) {
        let received = audio.count
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
            guard let self, self.capture == key, self.recording else { return }
            if self.audio.count == received {
                self.fail("未收到麦克风音频，请检查声音输入设备。")
            } else {
                self.watchProgress(key)
            }
        }
    }

    private func accept(_ bytes: Data, level: Float) {
        // MicrophonePCM emits whole 100 ms blocks until stop() flushes its tail synchronously.
        audio.append(bytes)
        let done = !recording
        let device = microphone.inputName
        if done { microphone.stop() }
        send(["type": "mic_audio", "capture": capture, "device": device,
              "level": level, "gate": gate(bytes.count / 2, level),
              "pcm": bytes.base64EncodedString(), "done": done])
    }

    private func fail(_ message: String) {
        let key = capture
        stop()
        send(["type": "mic_sample", "capture": key, "error": message])
    }

    private func replay() {
        player?.stop()
        player = try? AVAudioPlayer(data: wave())
        if player?.play() != true { fail("无法回放录音，请检查声音输出设备。") }
    }

    // AVAudioPlayer can play a WAVE buffer directly, without creating a temporary file.
    private func wave() -> Data {
        var data = Data("RIFF".utf8)
        func append<T: FixedWidthInteger>(_ value: T) {
            withUnsafeBytes(of: value.littleEndian) { data.append(contentsOf: $0) }
        }
        append(UInt32(36 + audio.count))
        data.append(contentsOf: "WAVEfmt ".utf8)
        append(UInt32(16))
        append(UInt16(1))  // Linear PCM
        append(UInt16(1))  // Mono
        append(UInt32(16000))
        append(UInt32(32000))
        append(UInt16(2))
        append(UInt16(16))
        data.append(contentsOf: "data".utf8)
        append(UInt32(audio.count))
        data.append(audio)
        return data
    }

    func stop() {
        let wasRecording = recording
        capture = ""
        audio = Data()
        player?.stop()
        player = nil
        if wasRecording { microphone.stop() }
    }
}
