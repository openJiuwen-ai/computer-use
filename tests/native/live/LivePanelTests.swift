// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// swiftc -swift-version 5 computer_use_agent/cli/panel/{Microphone,ForegroundTracker,LocalDictation,VoiceActivity}.swift \
//   tests/native/live/LivePanelTests.swift -o /tmp/live-panel-tests && /tmp/live-panel-tests
import Foundation
import Speech

@MainActor private final class FakePhrase: SpeechPhrase {
    let report: (DictationEvent) -> Void
    var chunks = [UInt8]()
    var finishes = 0
    var cancelled = false
    init(_ report: @escaping (DictationEvent) -> Void) { self.report = report }
    func append(_ data: Data) throws { chunks.append(data.first!) }
    func finish() { finishes += 1 }
    func cancel() { cancelled = true }
}

@MainActor private final class SimulatedSpeech {
    var stream: DictationStream!
    var phrases = [FakePhrase]()

    func begin(_ report: @escaping (DictationEvent) -> Void) {
        stream = DictationStream(report: report) { [unowned self] callback in
            let phrase = FakePhrase(callback)
            self.phrases.append(phrase)
            return phrase
        }
        stream.ready()
    }

    func feed(_ count: Int, _ value: UInt8 = 0) {
        for _ in 0..<count { stream.append(Data(repeating: value, count: 3200), level: value == 0 ? 0 : 0.08) }
    }
    func finish() { stream.finish() }
    func cancel() { stream.cancel() }
}

@main struct LivePanelTests {
    @MainActor static func main() async {
        let speech = SimulatedSpeech()
        var finals = [String]()
        var skipped = 0
        speech.begin { event in
            switch event {
            case .transcript(let value, true): finals.append(value)
            case .skipped: skipped += 1
            default: break
            }
        }
        speech.feed(719)
        precondition(speech.phrases.isEmpty)
        speech.feed(4, 1)
        let first = speech.phrases[0]
        first.report(.transcript("打开", final: true))
        speech.feed(11)
        precondition(finals.isEmpty)
        speech.feed(2, 2)
        speech.phrases[1].report(.transcript("日历", final: true))
        speech.feed(12)
        precondition(finals == ["打开日历"])
        speech.feed(3, 3)
        speech.feed(12)
        let timeout = speech.phrases[2]
        speech.feed(37)
        speech.feed(3, 4)
        precondition(timeout.cancelled && skipped == 1)
        timeout.report(.transcript("过期", final: true))
        let next = speech.phrases[3]
        precondition(next.chunks.suffix(3) == [4, 4, 4])
        speech.finish()
        next.report(.transcript("改用日程", final: true))
        next.report(.transcript("重复", final: true))
        speech.feed(3, 5)
        let last = speech.phrases[4]
        speech.cancel()
        last.report(.transcript("已取消", final: true))
        precondition(last.cancelled && finals == ["打开日历", "改用日程"])

        var callbacks: [@Sendable (SFSpeechRecognizerAuthorizationStatus) -> Void] = []
        let mic = Microphone { _ in fatalError("Speech authorization did not complete") }
        let local = LocalDictation(microphone: mic) { callbacks.append($0) }
        var denied = false
        local.begin { _ in fatalError("Cancelled request") }
        local.cancel()
        local.begin { if case .failure = $0 { denied = true } }
        callbacks[0](.authorized)
        callbacks[1](.denied)
        await withCheckedContinuation { done in DispatchQueue.main.async { done.resume() } }
        precondition(denied)
    }
}
