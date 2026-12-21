// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// swiftc -swift-version 5 computer_use_agent/cli/panel/Microphone.swift \
//   tests/native/realtime/MicrophoneTests.swift -o /tmp/test-mic && /tmp/test-mic
import AVFoundation

@main struct MicrophoneTests {
    static func samples(_ format: AVAudioFormat, _ frames: AVAudioFrameCount, _ value: Float) -> AVAudioPCMBuffer {
        guard let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames),
            let data = buffer.floatChannelData
        else { fatalError("Invalid test input") }
        buffer.frameLength = frames
        for channel in 0..<Int(format.channelCount) { data[channel].initialize(repeating: value, count: Int(frames)) }
        return buffer
    }

    static func verify(rate: Double, channels: AVAudioChannelCount, value: Float) throws {
        guard let format = AVAudioFormat(standardFormatWithSampleRate: rate, channels: channels),
            let pcm = MicrophonePCM(format)
        else { fatalError("Unsupported test format") }
        // Split 250 ms across arbitrary hardware buffer boundaries.
        let frames = AVAudioFrameCount(rate / 4)
        var chunks: [Data] = []
        func drain() throws {
            while let (chunk, level) = try pcm.pop() {
                chunks.append(chunk)
                precondition(abs(level - abs(value)) < 0.02)
            }
        }
        for count in [73, frames / 2, frames - frames / 2 - 73] {
            pcm.append(samples(format, count, value))
            try drain()
        }
        precondition(chunks.map(\.count) == [3200, 3200])
        try pcm.finish()
        try drain()
        precondition(chunks.map(\.count) == [3200, 3200, 1600], "Unexpected PCM lengths \(chunks.map(\.count))")
        // Decode one interior sample to verify byte order as well as volume.
        let sample = chunks[0].withUnsafeBytes {
            Int16(littleEndian: $0.loadUnaligned(fromByteOffset: 400, as: Int16.self))
        }
        precondition(abs(Float(sample) / 32768 - value) < 0.01)
        try pcm.finish()
        pcm.append(samples(format, 1600, value))
        try drain()
        precondition(chunks.count == 3)
    }

    @MainActor static func verifyPermissionCancellation() async {
        var pending: [@Sendable (Bool) -> Void] = []
        let mic = Microphone(requestAccess: { pending.append($0) })
        var errors: [Int] = []
        func begin(_ id: Int) {
            mic.start(
                onChunk: { _, _ in fatalError("No recording was authorized") },
                onError: { _ in
                    precondition(Thread.isMainThread)
                    errors.append(id)
                }, onReady: { fatalError("No recording was authorized") })
        }
        precondition(pending.isEmpty)
        begin(1)
        mic.stop()
        begin(2)
        precondition(pending.count == 2)
        pending[0](false)
        pending[1](false)
        await withCheckedContinuation { done in DispatchQueue.main.async { done.resume() } }
        precondition(errors == [2], "Cancelled permission requests must stay silent")
        mic.stop()
    }

    @MainActor static func main() async throws {
        await verifyPermissionCancellation()
        try verify(rate: 48000, channels: 2, value: -0.5)
        try verify(rate: 44100, channels: 1, value: 0.25)
        try verify(rate: 16000, channels: 1, value: 0)
    }
}
