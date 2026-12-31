// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// swiftc -swift-version 5 computer_use_agent/cli/panel/{Microphone,ForegroundTracker,LocalDictation,VoiceActivity}.swift \
//   tests/native/live/LivePanelTests.swift -o /tmp/live-panel-tests && /tmp/live-panel-tests
import Foundation

@MainActor private final class FakePhrase: SpeechPhrase {
    let report: (DictationEvent) -> Void
    var chunks = [UInt8]()
    var finishes = 0
    var cancelled = false
    init(_ report: @escaping (DictationEvent) -> Void) { self.report = report }
    func append(_ data: Data, pause: Bool) throws { chunks.append(data.first!) }
    func finish() { finishes += 1 }
    func cancel() { cancelled = true }
}

@MainActor private final class SimulatedSpeech {
    var stream: DictationStream!
    var phrases = [FakePhrase]()

    func begin(_ report: @escaping (DictationEvent) -> Void) {
        stream = DictationStream(report: report) { [unowned self] _, callback in
            let phrase = FakePhrase(callback)
            self.phrases.append(phrase)
            return phrase
        }
        stream.ready(inputKey: "test")
    }

    func feed(_ count: Int, _ value: UInt8 = 0) {
        for _ in 0..<count { stream.append(Data(repeating: value, count: 3200), level: value == 0 ? 0 : 0.08) }
    }
    func finish() { stream.finish() }
    func cancel() { stream.cancel() }
}

@main struct LivePanelTests {
    @MainActor static func checkQueuedBoundary() {
        let speech = SimulatedSpeech()
        var finals = [String]()
        speech.begin { if case .transcript(let text, true, _, _) = $0 { finals.append(text) } }
        speech.feed(2, 1)
        speech.finish()
        speech.feed(2, 2)
        speech.finish()
        speech.feed(2, 3)
        speech.phrases[0].report(.transcript("第一句", final: true))
        let second = speech.phrases[1]
        precondition(second.chunks == [2, 2] && second.finishes == 1, "Manual boundary lost while finishing")
        second.report(.transcript("第二句", final: true))
        precondition(speech.phrases[2].chunks == [3, 3] && finals == ["第一句", "第二句"])
    }

    @MainActor static func checkDrainTimeout() async throws {
        let speech = SimulatedSpeech()
        var events = [String]()
        speech.begin {
            switch $0 {
            case .skipped: events.append("跳过")
            case .transcript(let text, true, _, _): events.append(text)
            case .drained: events.append("结束")
            default: break
            }
        }
        speech.feed(2, 1)
        speech.finish()
        speech.feed(1, 2)
        speech.stream.drain()
        // No more PCM can drive a timeout once the hardware has stopped.
        for _ in 0..<60 {
            if speech.phrases.count == 2 { break }
            try await Task.sleep(nanoseconds: 100_000_000)
        }
        precondition(speech.phrases[0].cancelled && events == ["跳过"])
        speech.phrases[0].report(.transcript("已过期", final: true))
        precondition(speech.phrases[1].chunks == [2] && speech.phrases[1].finishes == 1)
        speech.phrases[1].report(.transcript("保留", final: true))
        speech.stream.drain()
        precondition(events == ["跳过", "保留", "结束"])
    }

    @MainActor static func main() async throws {
        checkQueuedBoundary()
        try await checkDrainTimeout()
        let speech = SimulatedSpeech()
        var finals = [String]()
        var skipped = 0
        speech.begin { event in
            switch event {
            case .transcript(let value, true, _, _): finals.append(value)
            case .skipped: skipped += 1
            default: break
            }
        }
        speech.feed(719)
        precondition(speech.phrases.isEmpty)
        speech.feed(4, 1)
        let first = speech.phrases[0]
        first.report(.transcript("打开", final: false))
        speech.feed(11)
        precondition(finals.isEmpty)
        speech.feed(2, 2)
        speech.feed(12)
        precondition(first.finishes == 1)
        first.report(.transcript("打开日历", final: true))
        precondition(finals == ["打开日历"])
        speech.feed(3, 3)
        speech.feed(12)
        let timeout = speech.phrases[1]
        speech.feed(37)
        speech.feed(3, 4)
        precondition(timeout.cancelled && skipped == 1)
        timeout.report(.transcript("过期", final: true))
        let next = speech.phrases[2]
        precondition(next.chunks.suffix(3) == [4, 4, 4])
        speech.finish()
        next.report(.transcript("改用日程", final: true))
        next.report(.transcript("重复", final: true))
        speech.feed(3, 5)
        let last = speech.phrases[3]
        speech.cancel()
        last.report(.transcript("已取消", final: true))
        precondition(last.cancelled && finals == ["打开日历", "改用日程"])

        var frames = [[String: Any]]()
        let decoder = DictationDecoder { frames.append($0) }
        let old = decoder.open("test") { _ in fatalError("Stale decoder result") }
        try old.append(Data([1, 2]), pause: false)
        old.cancel()
        var words = [String]()
        let new = decoder.open("test") { if case .transcript(let text, _, _, _) = $0 { words.append(text) } }
        try new.append(Data([3, 4]), pause: true)
        new.finish()
        precondition(frames.count == 4 && frames[1]["cancel"] as? Bool == true)
        precondition(frames[2]["pause"] as? Bool == true)
        precondition(frames[2]["pcm"] as? String == Data([3, 4]).base64EncodedString())
        precondition(frames[3]["final"] as? Bool == true)
        for i in [0, 2, 3, 3] {
            decoder.receive(["phrase": frames[i]["phrase"]!, "text": String(i), "final": i == 3])
        }
        precondition(words == ["2", "3"])
    }
}
