// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// Compile this fixture separately; its engine double replaces AVFoundation's engine only in this executable.
// swiftc -swift-version 5 computer_use_agent/cli/panel/Microphone.swift \
//   tests/native/live/MicrophoneRouteTests.swift -o /tmp/test-route && /tmp/test-route
import AVFoundation

final class AVAudioEngine: NSObject {
    static var starts = 0
    static var active: AVAudioEngine?
    let inputNode = Input()
    var isRunning = false

    final class Input {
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
        first.emit()  // Queued before the engine stopped, but delivered after the route was invalidated.
        first.changeRoute()
        first.changeRoute()
        try await Task.sleep(nanoseconds: 30_000_000)
        if let error = errors.first { throw Failure.unexpectedError(error) }
        let headset = try await waitForEngine()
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
    }
}
