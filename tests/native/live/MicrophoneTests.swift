// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// swiftc -swift-version 5 computer_use_agent/cli/panel/Microphone.swift \
//   tests/native/live/MicrophoneTests.swift -o /tmp/test-mic && /tmp/test-mic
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

    static func verifyLiveFlush(singlePacket: Bool) throws {
        guard let format = AVAudioFormat(standardFormatWithSampleRate: 16000, channels: 1),
            let pcm = MicrophonePCM(format)
        else { fatalError("Unsupported test format") }
        var lengths: [Int] = []
        if singlePacket {
            let input = samples(format, 1975, 0.25)
            input.floatChannelData?[0].advanced(by: 1600).update(repeating: -0.75, count: 375)
            pcm.append(input, capturedAt: 4.9)
        } else {
            pcm.append(samples(format, 1600, 0.25), capturedAt: 4.9)
            pcm.append(samples(format, 375, -0.75))
        }
        try pcm.flushAvailable { data, level in
            precondition(pcm.capturedAt == (lengths.isEmpty ? 4.9 : 5.0))
            precondition(abs(level - (lengths.isEmpty ? 0.25 : 0.75)) < 0.001)
            lengths.append(data.count)
        }
        precondition(lengths == [3200, 750], "Manual send must include the 375-sample tail: \(lengths)")
        try pcm.flushAvailable { _, _ in fatalError("Repeated flush replayed captured audio") }

        // The next phrase can arrive through the tap while the first is being delivered.
        pcm.append(samples(format, 320, -0.5))
        try pcm.flushAvailable { data, level in
            precondition(data.count == 640 && abs(level - 0.5) < 0.001)
            lengths.append(data.count)
            pcm.append(samples(format, 1000, 0.125))
        }
        precondition(lengths == [3200, 750, 640])
        let partial = try pcm.pop()
        precondition(partial == nil, "Ordinary draining should still wait for a full chunk")
        pcm.append(samples(format, 600, 0.125))
        guard let (next, rms) = try pcm.pop() else { fatalError("Recording stopped at a phrase boundary") }
        precondition(next.count == 3200 && abs(rms - 0.125) < 0.001)
        try pcm.finish()
        let duplicate = try pcm.pop()
        precondition(duplicate == nil, "Final stop replayed already flushed samples")
    }

    static func verifyResampledFlush(rate: Double, channels: AVAudioChannelCount) throws {
        guard let format = AVAudioFormat(standardFormatWithSampleRate: rate, channels: channels),
            let pcm = MicrophonePCM(format)
        else { fatalError("Unsupported test format") }
        // One 150 ms tap can exceed the number of frames requested by the converter.
        pcm.append(samples(format, AVAudioFrameCount(rate * 0.15), 0.25))
        var frames = 0
        try pcm.flushAvailable { data, level in
            precondition(abs(level - 0.25) < 0.02)
            frames += data.count / 2
        }
        // Allow the resampling filter's small delay without spilling the tail into the next phrase.
        precondition((2300...2400).contains(frames), "Only \(frames) of 2400 samples available before stop")
        try pcm.finish()
        while let (data, _) = try pcm.pop() { frames += data.count / 2 }
        precondition(frames == 2400)
    }

    static func verifyStopWithSubframeTail() throws {
        guard let format = AVAudioFormat(standardFormatWithSampleRate: 16000, channels: 1),
            let pcm = MicrophonePCM(format)
        else { fatalError("Unsupported test format") }
        // Stop after five complete 20 ms frames and before a sixth is available.
        pcm.append(samples(format, 1600, 0.25), capturedAt: 2.0)
        pcm.append(samples(format, 150, -0.5))
        let full = try pcm.pop()
        precondition(full?.0.count == 3200)
        try pcm.finish()
        guard let (tail, level) = try pcm.pop() else { fatalError("Stop lost the short final frame") }
        precondition(tail.count == 300 && abs(level - 0.5) < 0.001)
        precondition(pcm.capturedAt == 2.1)
        let duplicate = try pcm.pop()
        precondition(duplicate == nil)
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
        try verifyLiveFlush(singlePacket: false)
        try verifyLiveFlush(singlePacket: true)
        try verifyStopWithSubframeTail()
        try verifyResampledFlush(rate: 48000, channels: 2)
        try verifyResampledFlush(rate: 44100, channels: 1)
        try verify(rate: 48000, channels: 2, value: -0.5)
        try verify(rate: 44100, channels: 1, value: 0.25)
        try verify(rate: 16000, channels: 1, value: 0)
    }
}
