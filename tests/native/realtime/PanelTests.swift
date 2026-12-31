// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

@MainActor private final class TestDetector: VoiceDetector {
    private(set) var stopped = false
    var emit: (@MainActor (VoiceEvent) -> Void)?
    private(set) var samples = 0
    func append(_ data: Data) {
        precondition(!stopped)
        samples += data.count / 2
    }
    func speech() { emit?(.speech(through: samples)) }
    func stop() { stopped = true }
}

@MainActor private final class TestMicrophone: PanelMicrophone {
    var chunk: ((Data, Float) -> Void)?
    var fail: ((String) -> Void)?
    var capturedAt: TimeInterval?
    var tail: Data?
    var stopError: String?
    var starts = 0
    var deferredReady: (() -> Void)?
    var deferReady = false

    func start(
        onChunk: @escaping (Data, Float) -> Void, onError: @escaping (String) -> Void, onReady: @escaping () -> Void
    ) {
        precondition(chunk == nil)
        starts += 1
        chunk = onChunk
        fail = onError
        if deferReady { deferredReady = onReady } else { onReady() }
    }

    func flushAvailable() {
        if let data = tail {
            tail = nil
            chunk?(data, data.first == 0 ? 0 : 0.1)
        }
    }

    func stop() {
        flushAvailable()
        chunk = nil
        if let message = stopError {
            stopError = nil
            fail?(message)
        }
    }

    func feed(_ value: UInt8, count: Int = 1) {
        for _ in 0..<count { chunk?(Data(repeating: value, count: 3200), value == 0 ? 0 : 0.1) }
    }
}

@MainActor private final class TestPhrase: SpeechPhrase {
    let report: (DictationEvent) -> Void
    var pcm = Data()
    var pauses = [Int]()
    var finishes = 0
    var cancelled = false

    init(_ report: @escaping (DictationEvent) -> Void) { self.report = report }
    func append(_ data: Data, pause: Bool) throws {
        pcm.append(data)
        if pause { pauses.append(pcm.count / 32) }
    }
    func finish() { finishes += 1 }
    func cancel() { cancelled = true }
}

@MainActor private final class TestDictation {
    let mic = TestMicrophone()
    var phrases = [TestPhrase]()
    var messages = [[String: Any]]()
    lazy var local = LocalDictation(microphone: mic) { [unowned self] _, callback in
        let phrase = TestPhrase(callback)
        self.phrases.append(phrase)
        return phrase
    }
    lazy var capture = VoiceCapture(microphone: mic, local: local) { [unowned self] in self.messages.append($0) }
    func listen(_ key: String) async {
        capture.start(key, realtime: false)
        await withCheckedContinuation { done in DispatchQueue.main.async { done.resume() } }
        precondition(events(key).last == "ready")
    }
    func control(_ action: String, _ key: String) { capture.control(action, capture: key) }
    func events(_ key: String) -> [String] {
        messages.filter { $0["capture"] as? String == key }.map { $0["type"] as! String }
    }
}

@main struct PanelTests {
    @MainActor static func main() async {
        checkQuietReview()
        checkDecoderFailure()
        checkLocalPositions()
        await checkBackgroundAtBoundaries()
        await checkLocalBackground()
        await checkDictationLimit()
        await checkTruncatedDraft()
        await checkSpeakerAtLimit()
        await checkShortPause()
        await checkDrainAndReopen()
        await checkScopedCancel()
        await checkQueuedLimit()
        await checkLocalDeadline()
        await checkEarlyDrain()
        checkForegroundIdentity()
        checkDeadline()
        let mic = TestMicrophone()
        let detector = TestDetector()
        var messages = [[String: Any]]()
        let capture = VoiceCapture(microphone: mic, detector: { emit in
            detector.emit = emit
            return detector.stopped ? nil : detector
        }) { messages.append($0) }
        capture.start("a", realtime: true)
        mic.feed(0, count: 5)
        precondition(messages.count == 1)
        mic.feed(3, count: 3)
        detector.speech()
        precondition(messages[1]["type"] as? String == "start")
        mic.feed(0, count: 11)
        precondition(!messages.contains(where: { $0["type"] as? String == "finish" }))
        mic.feed(0)
        precondition(messages.last?["type"] as? String == "finish")
        let first = messages.count
        mic.feed(1, count: 5)
        capture.finish()
        precondition(messages.count > first && messages.last?["type"] as? String == "finish")
        precondition(messages.filter { $0["type"] as? String == "start" }.count == 2)
        precondition(messages.allSatisfy { $0["capture"] as? String == "a" })
        let late = mic.chunk
        capture.stop()
        let previous = messages.count
        late?(Data(repeating: 1, count: 3200), 0.1)
        precondition(messages.count == previous && mic.chunk == nil)
    }

    @MainActor static func checkQuietReview() {
        let mic = TestMicrophone()
        var frames = [[String: Any]]()
        let voice = VoiceCapture(microphone: mic) { frames.append($0) }
        let quiet = Data(repeating: 1, count: 3200)
        voice.start("first", realtime: false)
        for _ in 0..<6 { mic.chunk?(quiet, 0.006) }
        let blocks = frames.filter { $0["review"] as? String == "first" }
        precondition(blocks.count == 6 && blocks.first?["pcm"] as? String == quiet.base64EncodedString(),
                     "Weak input never reached local draft detection")
        precondition(!frames.contains { $0["type"] as? String == "activity" })
        voice.control("drain", capture: "first")
        precondition(frames.last?["final"] as? Bool == true)
        let result = ["type": "quiet_draft", "text": "打开设置"]
        voice.decoded(["review": "first", "event": result])
        precondition(frames.last?["type"] as? String == "quiet_draft" && frames.last?["capture"] as? String == "first")
        voice.decoded(["review": "first", "done": true])
        precondition(frames.last?["type"] as? String == "drained")

        voice.start("next", realtime: false)
        mic.chunk?(quiet, 0.006)
        mic.feed(1, count: 2)
        precondition(frames.contains { $0["review"] as? String == "next" && $0["cancel"] as? Bool == true })
        let count = frames.count
        for key in ["first", "next"] { voice.decoded(["review": key, "event": result]) }
        precondition(frames.count == count, "Normal onset must supersede pending drafts")
        voice.stop()

        voice.start("follow", realtime: false)
        voice.followUp()
        mic.chunk?(quiet, 0.006)
        precondition(!frames.contains { $0["review"] as? String == "follow" })
        voice.stop()
    }

    @MainActor static func checkLocalPositions() {
        let mic = TestMicrophone()
        var frames = [[String: Any]]()
        let voice = VoiceCapture(microphone: mic) { frames.append($0) }
        voice.start("normal", realtime: false)
        mic.feed(0, count: 8)
        mic.feed(1, count: 2)
        let id = frames.last!["phrase"] as! String
        // Only five chunks survived pre-roll. A partial chunk must advance the clock too.
        mic.chunk?(Data(count: 1600), 0)
        mic.feed(0, count: 2)
        let pause = frames.last!
        precondition(pause["quietMs"] as? Int == 250)
        precondition(pause["endSample"] as? Int == 12000, "Pause needs a phrase-relative sample position")
        let utterance = pause["utterance"] as! String
        voice.decoded(["phrase": id, "text": "继续", "final": false, "endSample": 10240])
        precondition(frames.last?["endSample"] as? Int == 10240)
        voice.decoded(["phrase": id, "progress": true, "endSample": 12000])
        precondition(frames.last?["type"] as? String == "progress")
        precondition(frames.last?["endSample"] as? Int == 12000 && frames.last?["utterance"] as? String == utterance)
        mic.feed(1)
        precondition(frames.last?["quietMs"] as? Int == 0 && frames.last?["endSample"] as? Int == 13600)
        voice.decoded(["phrase": id, "turnEnd": "继续", "endSample": 12000])
        precondition(frames.last?["type"] as? String == "transcript" && frames.last?["text"] as? String == "继续")
        precondition(frames.last?["endSample"] as? Int == 12000)
        precondition(frames.last?["final"] as? Bool == true && frames.last?["utterance"] as? String == utterance)
        voice.decoded(["phrase": id, "text": "停止", "final": false, "endSample": 13600])
        let second = frames.last!["utterance"] as! String
        precondition(frames.last?["text"] as? String == "停止" && !second.isEmpty && second != utterance)
        voice.decoded(["phrase": id, "progress": true, "endSample": 13600])
        precondition(frames.last?["type"] as? String == "progress" && frames.last?["utterance"] as? String == second)
        voice.finish()
        voice.decoded(["phrase": id, "skipped": "请重说本句。", "selectionFailed": true])
        precondition(frames.last?["selectionFailed"] as? Bool == true)
        precondition(frames.last?["type"] as? String == "skipped" && frames.last?["error"] as? String == "请重说本句。")
        mic.feed(2, count: 2)
        let next = frames.last!["phrase"] as! String
        precondition(next != id)
        voice.decoded(["phrase": id, "progress": true, "endSample": 13600])
        precondition(frames.last?["type"] as? String == "decode")
        mic.feed(0, count: 2)
        precondition(frames.last?["endSample"] as? Int == 6400)
        voice.finish()
        voice.decoded(["phrase": next, "text": "下一句", "final": true, "endSample": 6400])
        precondition(frames.last?["utterance"] as? String != utterance)
        precondition(frames.last?["text"] as? String == "下一句" && frames.last?["endSample"] as? Int == 6400)
        voice.stop()
    }

    @MainActor static func checkDecoderFailure() {
        let mic = TestMicrophone()
        var frames = [[String: Any]]()
        let voice = VoiceCapture(microphone: mic) { frames.append($0) }
        voice.start("a", realtime: false)
        mic.feed(1, count: 2)
        voice.control("drain", capture: "a")
        voice.start("b", realtime: false)
        mic.feed(2, count: 2)
        let id = frames.first { $0["phrase"] != nil }!["phrase"]!
        voice.decoded(["error": "解码器中断"])
        precondition(mic.chunk == nil)
        precondition(frames.filter { $0["type"] as? String == "failure" }.count == 2)
        voice.decoded(["phrase": id, "text": "过期", "final": true])
        precondition(!frames.contains { $0["type"] as? String == "transcript" })
        voice.start("c", realtime: false)
        mic.feed(3, count: 2)
        precondition(frames.last?["type"] as? String == "decode")
        voice.stop()
    }

    @MainActor static func checkBackgroundAtBoundaries() async {
        let test = TestDictation()
        let room = Data(repeating: 1, count: 3200)
        await test.listen("quiet")
        for _ in 0..<6 { test.mic.chunk?(room, 0.013) }
        precondition(test.events("quiet") == ["ready"] && test.phrases.isEmpty, "Quiet background started dictation")
        test.control("drain", "quiet")
        precondition(test.events("quiet") == ["ready", "drained"] && test.phrases.isEmpty)

        await test.listen("normal")
        test.mic.feed(2, count: 2)
        test.control("finish", "normal")
        test.mic.chunk?(room, 0.013)
        test.control("finish", "normal")
        test.mic.feed(3)
        test.phrases[0].report(.transcript("第一句", final: true))
        precondition(test.phrases.count == 1, "Quiet audio crossed a queued phrase boundary")
        test.control("drain", "normal")
        precondition(test.phrases.count == 2 && test.phrases[1].finishes == 1)
        precondition(test.phrases[1].pcm == Data(repeating: 3, count: 3200))
        test.capture.stop()
    }

    @MainActor static func checkLocalBackground() async {
        let test = TestDictation()
        let room = Data(repeating: 1, count: 3200)
        await test.listen("room")
        for _ in 0..<8 { test.mic.chunk?(room, 0.0125) }
        test.mic.feed(2)
        for _ in 0..<6 { test.mic.chunk?(room, 0.0125) }
        precondition(test.events("room") == ["ready"] && test.phrases.isEmpty, "Background amplified one tap")
        for _ in 0..<2 { test.mic.chunk?(room, 0.025) }
        precondition(test.events("room") == ["ready", "activity"] && test.phrases.count == 1)
        let phrase = test.phrases[0]
        for _ in 0..<4 { test.mic.chunk?(room, 0.0125) }
        let resumed = Data(repeating: 3, count: 3200)
        test.mic.chunk?(resumed, 0.02)
        precondition(phrase.pcm.suffix(3200) == resumed && test.messages.last?["quietMs"] as? Int == 0)
        let before = phrase.pcm.count
        for _ in 0..<12 { test.mic.chunk?(room, 0.0125) }
        precondition(phrase.finishes == 1, "Background prevented end of speech")
        precondition(
            phrase.pcm.dropFirst(before) == room + room + Data(count: 10 * room.count),
            "Keep the tail and silence background after the short pause without shifting the clock"
        )
        phrase.report(.transcript("取消", final: true))
        for _ in 0..<6 { test.mic.chunk?(room, 0.0125) }
        test.control("drain", "room")
        precondition(test.phrases.count == 1 && test.events("room").last == "drained")
    }

    @MainActor static func checkDictationLimit() async {
        // A loud room can start the level detector without producing a single word.
        let noise = TestDictation()
        await noise.listen("room")
        noise.mic.feed(0, count: 700)
        precondition(noise.phrases.isEmpty && noise.events("room") == ["ready"])
        noise.mic.feed(1, count: 597) // Includes 300 ms of pre-roll.
        let empty = noise.phrases[0]
        precondition(empty.finishes == 1 && empty.pcm.count == 60 * 32000,
                     "At the limit, flush the last audio before deciding if anyone spoke")
        empty.report(.transcript(" 。", final: true))
        precondition(noise.events("room").last == "drained" && noise.mic.chunk == nil)
        precondition(noise.messages.last?["limitReached"] as? Bool == true)
        precondition(noise.messages.allSatisfy { $0["error"] == nil && $0["text"] == nil })

        // If the 1.2 s end pause completes at the limit, the sentence is intact.
        let sentence = TestDictation()
        await sentence.listen("sentence")
        sentence.mic.feed(1, count: 588)
        sentence.mic.feed(0, count: 12)
        let normal = sentence.phrases[0]
        precondition(normal.finishes == 1 && normal.pcm.count == 60 * 32000)
        normal.report(.transcript("放在桌面。", final: true))
        precondition(sentence.messages.last?["text"] as? String == "放在桌面。")
        precondition(sentence.messages.last?["final"] as? Bool == true)
        sentence.capture.stop()
    }

    @MainActor static func checkTruncatedDraft() async {
        // A final-only recognition at the cap is still a real, possibly cut-off instruction.
        let long = TestDictation()
        await long.listen("limit")
        long.mic.feed(1, count: 599)
        let full = long.phrases[0]
        precondition(full.finishes == 0)
        long.mic.feed(2)
        precondition(full.finishes == 1 && full.pcm.last == 2)
        full.report(.transcript("把新文件放在", final: true))
        precondition(long.events("limit").last == "failure" && long.mic.chunk == nil)
        precondition(long.messages.last?["limitReached"] as? Bool == true)
        precondition(long.messages.last?["draft"] as? String == "把新文件放在")
        precondition(!long.events("limit").contains("transcript"))

        // A pending pause must not release a partial when the decoder catches up after cutoff.
        let delayed = TestDictation()
        await delayed.listen("late")
        delayed.mic.feed(1, count: 600)
        let blocked = delayed.phrases[0]
        blocked.report(.transcript("打开日历", final: false))
        blocked.report(.progress(endSample: 960000, resetHypothesis: false))
        precondition(delayed.events("late") == ["ready", "activity"])
        delayed.mic.feed(0, count: 40)
        precondition(delayed.events("late").last == "failure" && delayed.mic.chunk == nil)
        precondition(delayed.messages.last?["draft"] as? String == "打开日历")
        precondition((delayed.messages.last?["error"] as? String)?.contains("未收到最终转写") == true)
        blocked.report(.transcript("打开日历。", final: true))
        precondition(!delayed.events("late").contains("transcript"))
    }

    @MainActor static func checkSpeakerAtLimit() async {
        // Speaker turns share a decoder clock and have independent drafts.
        let turns = TestDictation()
        await turns.listen("turn")
        turns.mic.feed(1, count: 10)
        let first = turns.phrases[0]
        first.report(.transcript("已完成", final: false))
        first.report(.turnEnd("已完成。", endSample: 16000))
        turns.mic.feed(1, count: 590)
        first.report(.transcript("", final: true))
        precondition(turns.events("turn").last == "drained")
        precondition(turns.messages.compactMap { $0["text"] as? String } == ["已完成", "已完成。"])
        let ids = turns.messages.compactMap { $0["utterance"] as? String }
        precondition(ids.count == 3 && ids[0] == ids[1] && ids[1] != ids[2])

        let reset = TestDictation()
        await reset.listen("reset")
        reset.mic.feed(1, count: 10)
        reset.phrases[0].report(.transcript("开会", final: false))
        reset.phrases[0].report(.progress(endSample: 16000, resetHypothesis: true))
        reset.mic.feed(1, count: 590)
        reset.phrases[0].report(.transcript("", final: true))
        precondition(reset.events("reset").last == "drained" && reset.messages.last?["draft"] == nil)

        let selection = TestDictation()
        await selection.listen("selection")
        selection.mic.feed(1, count: 600)
        selection.phrases[0].report(.skipped("选声失败", selectionFailed: true))
        precondition(selection.events("selection") == ["ready", "activity", "failure"])
        precondition(selection.messages.last?["limitReached"] as? Bool == true && selection.mic.chunk == nil)
        precondition(selection.messages.last?["error"] as? String == "选声失败")
        precondition(selection.messages.last?["draft"] == nil)
    }

    @MainActor static func checkShortPause() async {
        let test = TestDictation()
        await test.listen("speech")
        test.mic.feed(1, count: 2)
        let phrase = test.phrases[0]
        phrase.report(.transcript("打开日历", final: false))
        test.mic.feed(0, count: 4)
        let pauses = test.messages.filter { $0["type"] as? String == "pause" }
        precondition(pauses.compactMap { $0["quietMs"] as? Int } == [200, 400])
        precondition(phrase.pauses == [400, 600])
        precondition(phrase.finishes == 0 && test.phrases.count == 1)
        test.mic.feed(1, count: 2)
        test.mic.feed(0, count: 12)
        precondition(phrase.finishes == 1 && test.phrases.count == 1)
        precondition(test.messages.compactMap { $0["quietMs"] as? Int } == [200, 400, 0, 200, 400, 1200])
        phrase.report(.transcript("打开日历查看周末", final: true))
        precondition(test.messages.last?["final"] as? Bool == true)
        test.capture.stop()
    }

    @MainActor static func checkDrainAndReopen() async {
        let test = TestDictation()
        await test.listen("a")
        test.mic.feed(1, count: 2)
        test.phrases[0].report(.transcript("打开", final: false))
        test.mic.feed(2, count: 2)
        test.phrases[0].report(.transcript("打开日", final: false))
        test.mic.feed(0, count: 12)
        test.mic.feed(3, count: 2)
        test.mic.feed(0, count: 12)
        test.mic.tail = Data(repeating: 4, count: 750)
        test.control("drain", "a")
        precondition(test.mic.chunk == nil && test.phrases.count == 1 && test.phrases[0].finishes == 1)
        await test.listen("b")
        test.mic.feed(5)
        precondition(test.events("b") == ["ready"])
        test.mic.feed(5)
        precondition(test.events("b") == ["ready", "activity"] && test.phrases.count == 1)
        test.mic.tail = Data(repeating: 6, count: 300)
        test.control("finish", "b")
        precondition(test.mic.chunk != nil)
        test.mic.feed(7, count: 2)
        test.control("drain", "b")
        test.control("drain", "b")
        test.phrases[0].report(.transcript("打开日历", final: true))
        precondition(test.phrases[1].finishes == 1 && test.phrases[1].pcm.first == 3)
        test.phrases[1].report(.transcript("提醒", final: false))
        test.phrases[1].report(.failure("识别失败"))
        precondition(test.phrases[2].pcm == Data(repeating: 4, count: 750) && test.phrases[2].finishes == 1)
        test.phrases[2].report(.transcript("明天", final: true))
        precondition(test.events("a").suffix(2) == ["transcript", "drained"])
        precondition(test.phrases[3].pcm == Data(repeating: 5, count: 6400) + Data(repeating: 6, count: 300))
        precondition(test.phrases[3].finishes == 1)
        test.phrases[3].report(.transcript("下一次", final: true))
        precondition(test.phrases[4].pcm == Data(repeating: 7, count: 6400) && test.phrases[4].finishes == 1)
        test.phrases[4].report(.transcript("最后", final: true))
        precondition(test.events("b") == ["ready", "activity", "transcript", "transcript", "drained"])
        let ids = test.messages.filter { $0["type"] as? String != "pause" }.compactMap { $0["utterance"] as? String }
        precondition(ids.count == 8 && ids[0] == ids[1] && ids[1] == ids[2] && ids[3] == ids[4])
        precondition(Set(ids).count == 5 && !ids.contains(""))
        let words = test.messages.compactMap { $0["text"] as? String }
        precondition(words == ["打开", "打开日", "打开日历", "提醒", "明天", "下一次", "最后"])
    }

    @MainActor static func checkScopedCancel() async {
        let test = TestDictation()
        await test.listen("a")
        test.mic.feed(1, count: 2)
        test.control("drain", "a")
        await test.listen("b")
        test.mic.feed(2, count: 2)
        test.control("drain", "b")
        await test.listen("c")
        test.mic.feed(3, count: 2)
        test.control("mute", "b")
        test.control("mute", "a")
        test.control("mute", "a")
        test.control("finish", "a")
        test.control("drain", "a")
        precondition(test.phrases.count == 2 && test.phrases[0].cancelled && test.phrases[1].pcm.first == 3)
        precondition(test.mic.chunk != nil && test.phrases[1].finishes == 0)
        test.control("mute", "c")
        precondition(test.phrases[1].cancelled && test.mic.chunk == nil)
        let count = test.messages.count
        test.phrases[0].report(.transcript("旧指令", final: true))
        test.phrases[1].report(.failure("已取消"))
        precondition(test.messages.count == count)
    }

    @MainActor static func checkQueuedLimit() async {
        let test = TestDictation()
        await test.listen("old")
        test.mic.feed(1, count: 2)
        test.control("drain", "old")
        await test.listen("new")
        test.mic.feed(2, count: 301)
        precondition(test.events("new").last == "failure" && test.mic.chunk == nil)
        precondition(test.phrases.count == 1 && !test.phrases[0].cancelled)
        test.phrases[0].report(.transcript("仍然生效", final: true))
        precondition(test.events("old").last == "drained")
    }

    @MainActor static func checkLocalDeadline() async {
        let test = TestDictation()
        var clock: TimeInterval = 10
        test.capture.now = { clock }
        await test.listen("first")
        test.control("deadline", "old")
        clock = 16
        test.capture.checkDeadline()
        precondition(test.events("first") == ["ready"])
        test.control("deadline", "first")
        test.control("resume", "old")
        clock = 22
        test.capture.checkDeadline()
        precondition(test.events("first").last == "expired")
        test.control("mute", "first")
        await test.listen("second")
        test.control("deadline", "second")
        test.mic.capturedAt = 26.95
        test.mic.feed(1)
        clock = 27.05
        test.capture.checkDeadline()
        test.mic.capturedAt = clock
        test.mic.feed(1)
        test.capture.checkDeadline()
        precondition(test.events("second") == ["ready", "activity"])
        test.capture.stop()
    }

    @MainActor static func checkEarlyDrain() async {
        let test = TestDictation()
        test.mic.deferReady = true
        test.capture.start("pending", realtime: false)
        test.control("drain", "pending")
        await withCheckedContinuation { done in DispatchQueue.main.async { done.resume() } }
        test.mic.deferredReady?()
        precondition(test.mic.starts == 1 && test.mic.chunk == nil && test.events("pending") == ["drained"])
        test.mic.deferReady = false
        await test.listen("fault")
        test.mic.stopError = "无法处理麦克风音频。"
        test.control("drain", "fault")
        precondition(test.events("fault") == ["ready", "failure", "drained"])
    }

    @MainActor static func checkDeadline() {
        let mic = TestMicrophone()
        var clock: TimeInterval = 20
        var events = [String]()
        let capture = VoiceCapture(microphone: mic, detector: { _ in nil }) { events.append($0["type"] as! String) }
        capture.now = { clock }
        capture.start("quiet", realtime: true)
        mic.feed(0, count: 120)
        precondition(events.last == "failure" && mic.chunk == nil)
        capture.start("active", realtime: true, activeTask: true)
        mic.feed(0, count: 120)
        precondition(events.last == "ready")
        capture.followUp()
        mic.capturedAt = 24.95
        mic.feed(1)
        clock = 25.05
        capture.checkDeadline()
        mic.capturedAt = 25.05
        mic.feed(1, count: 4)
        precondition(events.contains("start") && !events.contains("expired"))
        capture.stop()
        capture.start("late", realtime: true, activeTask: true)
        capture.followUp()
        clock = 30.1
        mic.capturedAt = clock
        mic.feed(1, count: 4)
        capture.checkDeadline()
        precondition(events.last == "expired" && events.filter { $0 == "start" }.count == 1)
        capture.stop()
    }

    @MainActor static func checkForegroundIdentity() {
        typealias Tracker = ForegroundTracker
        let editor = Tracker.Owner(pid: 8, name: "Editor", launch: Date())
        let panel = Tracker.Owner(pid: 9, name: "Panel", launch: nil)
        let original = Tracker.Window(number: 32, title: "Draft")
        let sibling = Tracker.Window(number: 33, title: "Draft")
        var current: Tracker.Owner? = editor
        var live = true
        var visible: [Tracker.Window]? = [original, sibling]
        var scheduled = [Int: () -> Void]()
        var reads = 0
        let tracker = Tracker(
            panel: panel.pid, front: { current }, running: { owner in live && owner == editor },
            lookup: { pid, complete in
                precondition(pid == editor.pid)
                reads += 1
                complete(visible)
            })
        tracker.schedule = { scheduled[$0] = $1 }
        var results = [Tracker.Selection]()
        func resolve() { tracker.resolve { results.append($0) } }
        func failure(_ reason: Tracker.Failure) {
            guard case .failure(let actual) = results.last else { preconditionFailure() }
            precondition(actual == reason)
        }
        tracker.remember()
        current = panel
        visible = [sibling, .init(number: original.number, title: "Revised")]
        resolve()
        guard case .success(let (owner, window)) = results.last else { preconditionFailure() }
        precondition(owner == editor && window.number == original.number && window.title == "Revised")
        visible = [sibling]
        resolve()
        precondition(results.count == 1)
        scheduled[60]?()
        failure(.replaced)
        scheduled[300]?()
        precondition(results.count == 2 && reads == 4)
        visible = nil
        resolve()
        visible = [original]
        scheduled[60]?()
        precondition((try? results.last?.get().1.number) == original.number)
        current = nil
        resolve()
        current = Tracker.Owner(pid: 18, name: editor.name, launch: nil)
        scheduled[60]?()
        failure(.changed)
        current = panel
        live = false
        resolve()
        failure(.replaced)
        visible = []
        live = true
        current = editor
        tracker.remember()
        current = panel
        resolve()
        failure(.panel)
    }
}
