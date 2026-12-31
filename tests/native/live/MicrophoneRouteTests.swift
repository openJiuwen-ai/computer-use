// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// Compile this fixture separately; its engine double replaces AVFoundation's engine only in this executable.
// swiftc -swift-version 5 computer_use_agent/cli/panel/Microphone.swift \
//   tests/native/live/MicrophoneRouteTests.swift -o /tmp/test-route && /tmp/test-route
import AVFoundation

// No output device is opened. Keep the in-memory replay payload for inspection.
final class AVAudioPlayer {
    static var played: [Data] = []
    static var stops = 0
    static var canPlay = true
    let data: Data

    init(data: Data) throws { self.data = data }
    func play() -> Bool {
        guard Self.canPlay else { return false }
        Self.played.append(data)
        return true
    }
    func stop() { Self.stops += 1 }
}

final class AVAudioEngine: NSObject {
    static var starts = 0
    static var active: AVAudioEngine?
    static var device: (id: AudioDeviceID, name: String)? = (7, "USB 输入")
    let inputNode = Input()
    var isRunning = false

    final class Input {
        let inputDevice = AVAudioEngine.device
        let format = AVAudioFormat(standardFormatWithSampleRate: starts == 0 ? 48000 : 16000, channels: 1)!
        var tap: AVAudioNodeTapBlock?
        func inputFormat(forBus: AVAudioNodeBus) -> AVAudioFormat { format }
        func outputFormat(forBus: AVAudioNodeBus) -> AVAudioFormat { format }
        func installTap(onBus: AVAudioNodeBus, bufferSize: AVAudioFrameCount, format: AVAudioFormat?,
                        block: @escaping AVAudioNodeTapBlock) {
            precondition(tap == nil)
            tap = block
        }
        func removeTap(onBus: AVAudioNodeBus) { tap = nil }
    }

    func start() throws {
        precondition(Self.active == nil)
        Self.starts += 1
        Self.active = self
        isRunning = true
    }

    func stop() {
        isRunning = false
        if Self.active === self { Self.active = nil }
    }

    func changeRoute() {
        isRunning = false
        NotificationCenter.default.post(name: .AVAudioEngineConfigurationChange, object: self)
    }

    func emit() {
        let buffer = AVAudioPCMBuffer(pcmFormat: inputNode.format, frameCapacity: 1600)!
        buffer.frameLength = 1600
        buffer.floatChannelData![0].initialize(repeating: 0.25, count: 1600)
        inputNode.tap?(buffer, AVAudioTime(sampleTime: 0, atRate: inputNode.format.sampleRate))
    }
}

@main @MainActor struct MicrophoneRouteTests {
    static func waitForEngine() async throws -> AVAudioEngine {
        for _ in 0..<100 {
            if let engine = AVAudioEngine.active, engine.isRunning { return engine }
            try await Task.sleep(nanoseconds: 10_000_000)
        }
        throw Failure.noEngine
    }

    enum Failure: Error { case noEngine, unexpectedError(String) }

    static func checkMicTest() async throws {
        let mic = Microphone(requestAccess: { $0(true) })
        var frames = [[String: Any]]()
        let test = MicrophoneTest(microphone: mic, gate: { samples, level in
            precondition(samples == 1600 && abs(level - 0.25) < 0.001)
            return 0.015
        }) { frames.append($0) }
        test.control("listen", capture: "a")
        let engine = try await waitForEngine()
        let source = mic.inputKey
        precondition(!source.isEmpty)
        engine.emit()
        await withCheckedContinuation { done in DispatchQueue.main.async { done.resume() } }
        test.control("replay", capture: "a")
        test.control("mute", capture: "stale")
        precondition(AVAudioPlayer.played.isEmpty && engine.isRunning)
        // Queue more than five seconds before the main actor can drain the tap.
        // stop() synchronously delivers the surplus PCM to the original callback.
        for _ in 0..<53 { engine.emit() }
        await withCheckedContinuation { done in DispatchQueue.main.async { done.resume() } }
        precondition(!engine.isRunning && frames.count == 50)
        var pcm = Data()
        for (n, frame) in frames.enumerated() {
            precondition(frame["type"] as? String == "mic_audio" && frame["capture"] as? String == "a")
            precondition(frame["device"] as? String == "USB 输入")
            precondition(frame["done"] as? Bool == (n == 49))
            precondition(frame["gate"] as? Float == 0.015 && abs((frame["level"] as! Float) - 0.25) < 0.001)
            let bytes = Data(base64Encoded: frame["pcm"] as! String)!
            precondition(bytes.count == 3200)
            pcm.append(bytes)
        }
        test.control("replay", capture: "stale")
        precondition(AVAudioPlayer.played.isEmpty)
        test.control("replay", capture: "a")
        let wav = AVAudioPlayer.played[0]
        precondition(wav.count == 44 + 160000 && wav.suffix(pcm.count) == pcm)
        precondition(wav.prefix(4) == Data("RIFF".utf8) && wav[24..<28] == Data([128, 62, 0, 0]))
        test.control("mute", capture: "a")
        test.control("replay", capture: "a")
        precondition(AVAudioPlayer.stops == 1 && AVAudioPlayer.played.count == 1 && !test.active)

        test.control("listen", capture: "b")
        let cancelled = try await waitForEngine()
        precondition(mic.inputKey == source)
        cancelled.emit()
        test.control("mute", capture: "b")
        precondition(frames.count == 50 && !cancelled.isRunning)
        AVAudioEngine.device = (8, "头戴耳机")
        test.control("listen", capture: "c")
        let headset = try await waitForEngine()
        precondition(mic.inputKey != source)
        headset.emit()
        await withCheckedContinuation { done in DispatchQueue.main.async { done.resume() } }
        precondition(frames.count == 51 && frames.last?["device"] as? String == "头戴耳机")
        headset.changeRoute()
        await withCheckedContinuation { done in DispatchQueue.main.async { done.resume() } }
        precondition(frames.last?["type"] as? String == "mic_sample" && frames.last?["error"] is String)
        precondition(frames.last?["capture"] as? String == "c" && !test.active)

        mic.start(onChunk: { _, _ in }, onError: { _ in }, onReady: {})
        let speech = try await waitForEngine()
        test.control("listen", capture: "busy")
        test.stop()
        precondition(frames.last?["error"] is String && frames.last?["capture"] as? String == "busy")
        precondition(speech.isRunning)
        mic.stop()

        test.control("listen", capture: "replay-error")
        let next = try await waitForEngine()
        for _ in 0..<50 { next.emit() }
        await withCheckedContinuation { done in DispatchQueue.main.async { done.resume() } }
        AVAudioPlayer.canPlay = false
        test.control("replay", capture: "replay-error")
        precondition(!test.active && frames.last?["error"] as? String == "无法回放录音，请检查声音输出设备。")
        precondition(frames.last?["capture"] as? String == "replay-error")

        test.control("listen", capture: "stalled")
        let stalled = try await waitForEngine()
        stalled.emit()
        try await Task.sleep(nanoseconds: 4_500_000_000)
        precondition(!test.active && !stalled.isRunning, "A stalled device must relinquish microphone ownership")
        precondition(frames.last?["capture"] as? String == "stalled" && frames.last?["error"] is String)
    }

    static func main() async throws {
        var permissions = 0
        let mic = Microphone(requestAccess: { permissions += 1; $0(true) })
        var events: [String] = []
        var errors: [String] = []
        func begin() {
            mic.start(onChunk: { data, _ in events.append("pcm-\(data.count)") },
                      onError: { errors.append($0) }, onReady: { events.append("ready") })
        }
        begin()
        let first = try await waitForEngine()
        let firstFormat = mic.inputKey
        first.emit()  // Queued before the engine stopped, but delivered after the route was invalidated.
        first.changeRoute()
        first.changeRoute()
        try await Task.sleep(nanoseconds: 30_000_000)
        if let error = errors.first { throw Failure.unexpectedError(error) }
        let headset = try await waitForEngine()
        precondition(mic.inputKey != firstFormat, "Input format change must reset speech level history")
        precondition(headset !== first && permissions == 1 && events.isEmpty)
        precondition(first.inputNode.tap == nil && headset.inputNode.format.sampleRate == 16000)
        headset.emit()
        headset.emit()
        try await Task.sleep(nanoseconds: 30_000_000)
        precondition(events == ["ready", "pcm-3200", "pcm-3200"] && errors.isEmpty)
        mic.stop()
        precondition(AVAudioEngine.active == nil && events.count == 3)

        // A pending restart must not reopen a cancelled microphone or replace a later session.
        begin()
        let cancelled = try await waitForEngine()
        cancelled.changeRoute()
        try await Task.sleep(nanoseconds: 20_000_000)
        mic.stop()
        begin()
        let current = try await waitForEngine()
        try await Task.sleep(nanoseconds: 400_000_000)
        precondition(AVAudioEngine.active === current && AVAudioEngine.starts == 4 && errors.isEmpty)
        for _ in 0..<4 {
            let engine = try await waitForEngine()
            engine.changeRoute()
        }
        try await Task.sleep(nanoseconds: 300_000_000)
        precondition(errors.count == 1 && AVAudioEngine.active == nil && permissions == 3)
        precondition(AVAudioEngine.starts == 7 && events.count == 3)

        // Once a phrase has started, a device change must not silently join two recordings.
        begin()
        let live = try await waitForEngine()
        live.emit()
        try await Task.sleep(nanoseconds: 30_000_000)
        live.changeRoute()
        try await Task.sleep(nanoseconds: 200_000_000)
        precondition(AVAudioEngine.active == nil && AVAudioEngine.starts == 8)
        precondition(errors.count == 2 && events.suffix(2) == ["ready", "pcm-3200"])

        // The user may close the mic while the tap's first main-queue notification is still pending.
        begin()
        let short = try await waitForEngine()
        let prior = events.count
        short.emit()
        mic.stop()
        await Task.yield()
        precondition(events.dropFirst(prior) == ["pcm-3200"], "Stop discarded PCM captured before ready")
        precondition(AVAudioEngine.active == nil && short.inputNode.tap == nil)
        try await checkMicTest()
    }
}
