// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// swiftc -swift-version 5 computer_use_agent/cli/panel/{Microphone,PanelState,LocalDictation}.swift \
//   tests/native/live/LivePanelTests.swift -o /tmp/live-panel-tests && /tmp/live-panel-tests
import Foundation
import Speech

@MainActor private final class StubDictation: PanelDictation {
    var callbacks = [(DictationEvent) -> Void]()
    var finished = 0
    var cancelled = 0

    func begin(_ report: @escaping (DictationEvent) -> Void) { callbacks.append(report) }
    func finish() { finished += 1 }
    func cancel() { cancelled += 1 }
}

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

@MainActor private final class SimulatedSpeech: PanelDictation {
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
        await checkSpeechPermission()
        checkManualSendThenPause()
        checkListeningDuringExecution()
        checkContinuousVoice()
        checkBackgroundPause()
        checkAudioBoundaries()
        checkEarlyFinalAndTimeout()
        let speech = StubDictation()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) {
            events.append($0)
        }
        let stop = ["type": "stop"]
        precondition(panel.canStart && speech.callbacks.isEmpty)
        panel.receive(["type": "status", "text": "已就绪", "busy": false])
        precondition(!panel.busy && panel.reply == "已就绪")
        panel.editDraft("打开网页")
        panel.submit()
        precondition(events == [["type": "text", "text": "打开网页"]] && panel.busy)
        panel.receive(["type": "status", "text": "打开中", "busy": true])
        precondition(panel.canStart && panel.reply == "打开中")
        panel.editDraft("改")
        panel.editDraft("改用浏览器")
        precondition(events.count == 2 && events.last == stop)
        panel.submit()
        precondition(events.last == ["type": "text", "text": "改用浏览器"])
        panel.cancel()
        precondition(events.last == stop && panel.canStart)
        panel.editDraft("继续")
        panel.submit()
        precondition(events.last == ["type": "text", "text": "继续"])
        panel.startDictation()
        precondition(events.count == 5 && speech.callbacks.count == 1)
        let first = speech.callbacks[0]
        first(.ready)
        precondition(panel.phase == .listening && events.count == 5)
        first(.transcript("改成", final: false))
        precondition(events.count == 6 && events.last == stop)
        panel.receive(["type": "status", "text": "已停止", "busy": false])
        precondition(panel.phase == .listening && panel.draft == "改成")
        first(.transcript("改成蓝色", final: false))
        precondition(panel.draft == "改成蓝色" && events.count == 6)
        panel.sendPhrase()
        precondition(speech.finished == 1 && events.count == 6)
        first(.transcript("改成蓝色标题", final: true))
        precondition(events.last == ["type": "text", "text": "改成蓝色标题"])
        precondition(panel.phase == .listening && speech.cancelled == 0)
        panel.closeMicrophone()
        first(.transcript("旧转写", final: true))
        precondition(events.count == 7 && panel.draft.isEmpty)
        panel.startDictation()
        let second = speech.callbacks[1]
        panel.cancel()
        second(.ready)
        second(.transcript("已取消", final: true))
        precondition(panel.draft.isEmpty && panel.canStart && speech.cancelled > 0)
        panel.receive(["type": "status", "text": "已接管", "busy": false])
        let baseline = events.count
        panel.editDraft("前缀")
        panel.startDictation()
        let third = speech.callbacks[2]
        third(.ready)
        third(.transcript("第一段", final: false))
        precondition(panel.draft.contains("前缀") && panel.draft.contains("第一段"))
        panel.editDraft("手动纠正")
        third(.transcript("迟到转写", final: true))
        precondition(panel.draft == "手动纠正" && events.count == baseline)
        panel.startDictation()
        speech.callbacks[3](.failure("未获得语音识别权限"))
        precondition(panel.notice.contains("语音") && panel.canStart && panel.draft == "手动纠正")
        panel.startDictation()
        speech.callbacks[4](.ready)
        speech.callbacks[4](.transcript("当前文字", final: false))
        panel.closeMicrophone()
        speech.callbacks[4](.transcript("关麦后迟到的终稿", final: true))
        precondition(events.count == baseline && panel.draft == "手动纠正 当前文字" && panel.canStart)
        panel.editDraft(String(repeating: "\n\"", count: 20000))
        panel.submit()
        precondition(events.count == baseline && !panel.notice.isEmpty && !panel.draft.isEmpty)
        panel.editDraft("新指令")
        panel.submit()
        precondition(events.last == ["type": "text", "text": "新指令"])
        panel.startDictation()
        let pending = speech.callbacks[5]
        pending(.ready)
        pending(.transcript("取消前的草稿", final: false))
        panel.sendPhrase()
        precondition(panel.phase == .submitting)
        let beforeCancel = events.count
        panel.cancel()
        pending(.transcript("不能发送", final: true))
        precondition(events.count == beforeCancel && panel.draft.isEmpty)
        panel.startDictation()
        let edit = speech.callbacks[6]
        edit(.ready)
        edit(.transcript("只编辑", final: false))
        panel.sendPhrase()
        panel.closeMicrophone()
        edit(.transcript("不能发送", final: true))
        precondition(events.count == beforeCancel && panel.draft == "只编辑" && panel.canStart)
        panel.startDictation()
        let empty = speech.callbacks[7]
        empty(.ready)
        empty(.transcript("不完整", final: false))
        panel.sendPhrase()
        empty(.transcript("  ", final: true))
        precondition(events.count == beforeCancel && !panel.notice.isEmpty && panel.phase == .listening)
        precondition(panel.draft == "只编辑")
    }

    @MainActor private static func checkManualSendThenPause() {
        let speech = SimulatedSpeech()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) { events.append($0) }
        panel.startDictation()
        speech.feed(2, 1)
        panel.sendPhrase()
        let first = speech.phrases[0]
        precondition(first.finishes == 1 && panel.phase == .submitting && events.isEmpty)
        first.report(.transcript("打开日历", final: true))
        panel.receive(["type": "status", "text": "已打开", "busy": false])
        precondition(panel.phase == .listening && panel.dictating)
        speech.feed(3, 2)
        speech.feed(12)
        let second = speech.phrases[1]
        precondition(second.finishes == 1 && events.count == 1)
        second.report(.transcript("下个月", final: true))
        precondition(events == [["type": "text", "text": "打开日历"], ["type": "text", "text": "下个月"]])
        precondition(panel.phase == .listening && panel.dictating)
        panel.closeMicrophone()
        precondition(!panel.dictating && panel.phase == .executing)
    }

    @MainActor private static func checkListeningDuringExecution() {
        let speech = SimulatedSpeech()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) { events.append($0) }
        panel.editDraft("打开日历")
        panel.submit()
        panel.startDictation()
        speech.feed(30)
        precondition(panel.dictating && panel.remotePhase == .executing && events.count == 1)
        panel.closeMicrophone()
        precondition(panel.phase == .executing && events.count == 1)
        panel.startDictation()
        panel.receive(["type": "status", "text": "已打开", "busy": false])
        precondition(panel.canManageResult && panel.dictating && panel.reply == "已打开")
        panel.clearResult()
        precondition(panel.dictating && panel.reply.isEmpty && events.count == 1)
        panel.cancel()
    }

    @MainActor private static func checkContinuousVoice() {
        let speech = StubDictation()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) {
            events.append($0)
        }
        panel.startDictation()
        let receive = speech.callbacks[0]
        receive(.ready)
        receive(.transcript("打开", final: false))
        precondition(events.isEmpty)
        receive(.transcript("打开计算器", final: true))
        precondition(events == [["type": "text", "text": "打开计算器"]], "Speak and pause should send once")
        panel.receive(["type": "status", "text": "正在打开", "busy": true])
        precondition(panel.dictating && panel.phase == .listening && panel.draft.isEmpty)
        precondition(speech.cancelled == 0 && speech.callbacks.count == 1)
        receive(.transcript("改", final: false))
        receive(.transcript("改成", final: false))
        precondition(events.count == 2 && events.last == ["type": "stop"])
        panel.receive(["type": "status", "text": "已停", "busy": false])
        receive(.transcript("改成日历", final: true))
        precondition(events.count == 3 && events.last == ["type": "text", "text": "改成日历"])
        precondition(panel.phase == .listening && panel.draft.isEmpty)
        panel.cancel()
        receive(.transcript("取消后", final: true))
        precondition(events.count == 4 && events.last == ["type": "stop"] && !panel.dictating)
    }

    @MainActor private static func checkBackgroundPause() {
        let speech = SimulatedSpeech()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) { events.append($0) }
        panel.startDictation()
        func roomNoise(_ count: Int) {
            for index in 0..<count {
                speech.stream.append(Data(count: 3200), level: index.isMultiple(of: 2) ? 0.012 : 0.014)
            }
        }
        speech.feed(4, 1)
        let first = speech.phrases[0]
        first.report(.transcript("打开", final: false))
        roomNoise(11)
        precondition(first.finishes == 0 && events.isEmpty)
        speech.feed(3, 2)
        roomNoise(7)
        first.report(.transcript("打开日历", final: false))
        roomNoise(6)
        precondition(first.finishes == 0, "Do not cut off a quiet continuation")
        first.report(.transcript("打开日历", final: false))
        roomNoise(6)
        precondition(first.finishes == 1, "Room noise blocked automatic submission")
        precondition(events.isEmpty, "Partial words must not be submitted")
        first.report(.transcript("打开日历", final: true))
        roomNoise(20)
        precondition(speech.phrases.count == 1 && panel.dictating)
        precondition(events == [["type": "text", "text": "打开日历"]])
        panel.interrupt()
        precondition(panel.dictating && events.last == ["type": "stop"])
        panel.receive(["type": "status", "busy": false, "text": "已停止"])
        speech.feed(4, 3)
        let second = speech.phrases[1]
        second.report(.transcript("下个月", final: true))
        roomNoise(12)
        precondition(events.count == 3 && events.last?["text"] == "下个月" && panel.dictating)
        panel.cancel()
    }

    @MainActor private static func checkAudioBoundaries() {
        let speech = SimulatedSpeech()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) {
            events.append($0)
        }
        panel.startDictation()
        speech.feed(719)
        precondition(speech.phrases.isEmpty && events.isEmpty && panel.dictating)
        speech.feed(2, 1)
        precondition(speech.phrases.count == 1, "A short phrase across an idle boundary was lost")
        let first = speech.phrases[0]
        first.report(.transcript("打开", final: false))
        speech.feed(11)
        precondition(events.isEmpty && first.finishes == 0)
        speech.feed(2, 2)
        speech.feed(12)
        panel.sendPhrase()
        precondition(first.finishes == 1 && events.isEmpty && panel.phase == .submitting)
        speech.feed(3, 3)
        precondition(speech.phrases.count == 1)
        first.report(.transcript("打开计算器", final: true))
        first.report(.transcript("重复的终稿", final: true))
        precondition(events == [["type": "text", "text": "打开计算器"]])
        precondition(speech.phrases.count == 2 && speech.phrases[1].chunks == [3, 3, 3])
        let second = speech.phrases[1]
        speech.feed(12)
        speech.feed(3, 4)
        second.report(.failure("本句未识别"))
        precondition(events.count == 1 && speech.phrases.count == 3 && panel.dictating)
        let third = speech.phrases[2]
        precondition(third.chunks == [4, 4, 4])
        second.report(.transcript("失败后迟到", final: true))
        third.report(.transcript("改用日历", final: false))
        panel.sendPhrase()
        third.report(.transcript("改用日历", final: true))
        precondition(events.suffix(2) == [["type": "stop"], ["type": "text", "text": "改用日历"]])
        speech.feed(610)
        precondition(events.count == 3 && panel.dictating && speech.phrases.count == 3)
        speech.feed(2, 5)
        speech.feed(12)
        panel.closeMicrophone()
        let last = speech.phrases[3]
        last.report(.transcript("不应打断日历", final: false))
        last.report(.transcript("不应发送", final: true))
        precondition(last.cancelled && !panel.dictating && panel.phase == .executing && events.count == 3)
        panel.receive(["type": "status", "text": "完成", "busy": false])
        panel.startDictation()
        speech.feed(1, 6)
        panel.sendPhrase()
        precondition(speech.phrases.count == 5 && speech.phrases[4].chunks == [6])
        speech.phrases[4].report(.transcript("", final: true))
        precondition(events.count == 3 && panel.dictating)
        speech.feed(600, 7)
        precondition(!panel.dictating && events.count == 3 && panel.notice.contains("上限"))
    }

    @MainActor private static func checkEarlyFinalAndTimeout() {
        let speech = SimulatedSpeech()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) {
            events.append($0)
        }
        panel.editDraft("请")
        panel.startDictation()
        speech.feed(4, 1)
        speech.phrases[0].report(.transcript("打开", final: true))
        speech.feed(11)
        precondition(events.isEmpty && panel.draft == "请 打开")
        speech.feed(2, 2)
        speech.phrases[1].report(.transcript("日历", final: true))
        speech.feed(12)
        precondition(events == [["type": "text", "text": "请 打开日历"]])
        panel.receive(["type": "status", "busy": false, "text": "完成"])
        speech.feed(3, 3)
        speech.feed(12)
        let timeout = speech.phrases[2]
        speech.feed(37)
        speech.feed(3, 4)
        precondition(timeout.cancelled && panel.dictating && events.count == 1)
        timeout.report(.transcript("过期", final: true))
        let next = speech.phrases[3]
        precondition(next.chunks.suffix(3) == [4, 4, 4])
        next.report(.transcript("继续操作", final: false))
        precondition(panel.draft == "继续操作")
        panel.closeMicrophone()
        next.report(.transcript("关闭后", final: true))
        precondition(!panel.busy && !panel.dictating && events.count == 1 && panel.draft == "继续操作")
    }

    @MainActor private static func checkSpeechPermission() async {
        var callbacks: [@Sendable (SFSpeechRecognizerAuthorizationStatus) -> Void] = []
        let mic = Microphone { _ in fatalError("Speech authorization did not complete") }
        let speech = LocalDictation(microphone: mic) { callbacks.append($0) }
        let panel = PanelState(dictation: speech) { _ in fatalError("Unexpected transmission") }
        precondition(callbacks.isEmpty)
        panel.startDictation()
        panel.cancel()
        panel.startDictation()
        precondition(callbacks.count == 2)
        callbacks[0](.authorized)
        callbacks[1](.denied)
        await withCheckedContinuation { done in DispatchQueue.main.async { done.resume() } }
        precondition(panel.notice.contains("允许语音识别") && panel.canStart)
    }
}
