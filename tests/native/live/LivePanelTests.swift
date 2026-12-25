// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// swiftc -swift-version 5 computer_use_agent/cli/panel/{Microphone,PanelState,LocalDictation,VoiceActivity}.swift \
//   tests/native/live/LivePanelTests.swift -o /tmp/live-panel-tests && /tmp/live-panel-tests
import Foundation
import Speech

@MainActor private final class StubDictation: PanelDictation {
    var callbacks = [(DictationEvent) -> Void]()
    var finished = 0
    var cancelled = 0

    func begin(continuous: Bool, _ report: @escaping (DictationEvent) -> Void) { callbacks.append(report) }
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

    func begin(continuous: Bool, _ report: @escaping (DictationEvent) -> Void) {
        stream = DictationStream(continuous: continuous, report: report) { [unowned self] callback in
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
        checkLateFinal()
        checkOlderStatus()
        checkMissingAck()
        checkSpokenCorrections()
        checkFollowupClock()
        checkEarlySpeech()
        checkModeSwitching()
        checkModelSwitching()
        checkNewSession()
        await checkSpeechPermission()
        checkListeningDuringExecution()
        checkContinuousVoice()
        checkManualSendThenPause()
        checkBackgroundPause()
        checkStopWhileListening()
        checkAudioBoundaries()
        checkEarlyFinalAndTimeout()
        let speech = StubDictation()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) { events.append($0) }
        let stop = ["type": "stop"]
        panel.automatic = false  // One-shot dictation keeps the previous draft controls.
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
        precondition(events.count == 1, "Draft edits do not stop a task")
        panel.submit()
        precondition(events.last == ["type": "text", "text": "改用浏览器"])
        panel.cancel()
        precondition(events.last == stop && panel.canStart)
        panel.editDraft("继续")
        panel.submit()
        precondition(events.last == ["type": "text", "text": "继续"])
        panel.startDictation()
        precondition(events.count == 4 && events.last?["type"] == "text" && speech.callbacks.count == 1)
        panel.receive(["type": "status", "text": "继续中", "busy": true, "id": "4"])
        let first = speech.callbacks[0]
        first(.ready)
        first(.transcript("改成", final: false))
        precondition(panel.phase == .listening && panel.draft == "改成")
        first(.transcript("改成蓝色", final: false))
        precondition(panel.draft == "改成蓝色" && events.count == 4)
        panel.finishDictation(sendText: true)
        precondition(speech.finished == 1 && events.count == 4)
        first(.transcript("改成蓝色标题", final: true))
        precondition(events.last?["type"] == "speech" && events.last?["text"] == "改成蓝色标题")
        first(.transcript("旧转写", final: true))
        precondition(events.count == 5 && panel.draft.isEmpty && !panel.dictating)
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
        speech.callbacks[4](.transcript("最终转写", final: true))
        precondition(events.count == baseline && panel.draft.contains("最终转写") && panel.canStart)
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
        panel.finishDictation(sendText: true)
        precondition(panel.phase == .submitting)
        let beforeCancel = events.count
        panel.cancel()
        pending(.transcript("不能发送", final: true))
        precondition(events.count == beforeCancel + 1 && events.last == stop && panel.draft.isEmpty)
        let stopped = events.count
        panel.startDictation()
        let edit = speech.callbacks[6]
        edit(.ready)
        panel.finishDictation(sendText: false)
        edit(.transcript("只编辑", final: true))
        precondition(events.count == stopped && panel.draft == "只编辑" && panel.canStart)
        panel.startDictation()
        let empty = speech.callbacks[7]
        empty(.ready)
        panel.finishDictation(sendText: true)
        empty(.transcript("  ", final: true))
        precondition(events.count == stopped && !panel.notice.isEmpty)
    }

    @MainActor private static func checkSpokenCorrections() {
        let speech = StubDictation()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) { events.append($0) }
        panel.editDraft("打开预约表单")
        panel.submit()
        panel.receive(["type": "status", "text": "打开中", "busy": true, "id": "1"])
        panel.automatic = false
        panel.startDictation()
        precondition(events.count == 1, "Starting one-shot dictation must not cancel the running task")
        let once = speech.callbacks[0]
        once(.ready)
        panel.finishDictation(sendText: false)
        once(.transcript("改成三点", final: true))
        precondition(!panel.dictating && panel.draft == "改成三点" && events.count == 1)
        panel.editDraft("改成四点")
        once(.transcript("迟到的结果", final: true))
        precondition(panel.draft == "改成四点" && events.count == 1)
        panel.automatic = true
        panel.startDictation()
        panel.switchMode(realtime: true)
        precondition(!panel.canSwitch && panel.modeHint.contains("关麦"))
        let listen = speech.callbacks[1]
        listen(.ready)
        listen(.transcript("几点", final: false))
        precondition(events.count == 1, "Partial speech must not cancel the running task")
        listen(.transcript("停", final: true))
        precondition(events.last?["type"] == "speech" && events.last?["text"] == "停")
        precondition(panel.remotePhase == .executing)
        panel.finishDictation(sendText: false)
        precondition(events.last?["action"] == "end_listening" && panel.remotePhase == .executing)
        panel.cancel()
        precondition(events.last?["type"] == "stop")
    }

    @MainActor private static func checkMissingAck() {
        let speech = StubDictation()
        var events = [[String: String]]()
        var time: TimeInterval = 0
        let panel = PanelState(dictation: speech) { events.append($0) }
        panel.now = { time }
        panel.startDictation()
        let listen = speech.callbacks[0]
        listen(.ready)
        listen(.transcript("打开日历", final: true))
        panel.receive(["type": "status", "id": "1", "text": "已打开", "busy": false])
        listen(.transcript("再看明天", final: true))
        time = 5
        panel.refreshListening()
        precondition(!panel.dictating && panel.canSwitch, "Missing receipt kept microphone open")
        precondition(panel.notice.contains("未知") && events.count == 3 && events.last?["action"] == "end_listening")
        panel.receive(["type": "status", "id": "1", "text": "正在查看", "busy": true])
        precondition(!panel.dictating && panel.busy && panel.notice.isEmpty)
        panel.receive(["type": "status", "id": "1", "text": "已查看", "busy": false])
        precondition(panel.canSwitch && events.count == 3)
    }

    @MainActor private static func checkLateFinal() {
        let speech = StubDictation()
        var events = [[String: String]]()
        var time: TimeInterval = 0
        let panel = PanelState(dictation: speech) { events.append($0) }
        panel.now = { time }
        panel.startDictation()
        let listen = speech.callbacks[0]
        listen(.ready)
        listen(.transcript("打开日历", final: true))
        panel.receive(["type": "status", "id": "1", "text": "已打开", "busy": false])
        time = 5.1
        listen(.activity(time, audible: true, confirmed: true))
        listen(.finishing)
        listen(.transcript("过期语句", final: true))
        panel.refreshListening()
        precondition(!panel.dictating && panel.canSwitch, "Expired final left the panel transcribing forever")
        precondition(events.count == 2 && events.last?["action"] == "end_listening" && panel.draft.isEmpty)
    }

    @MainActor private static func checkOlderStatus() {
        let speech = StubDictation()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) { events.append($0) }
        panel.editDraft("打开日历")
        panel.submit()
        panel.receive(["type": "status", "id": "1", "text": "正在处理", "busy": true])
        panel.editDraft("打开浏览器")
        panel.submit()
        panel.startDictation()
        let listen = speech.callbacks[0]
        listen(.ready)
        listen(.transcript("打开新标签页", final: true))
        panel.receive(["type": "status", "id": "1", "text": "旧回调", "busy": false])
        precondition(events.count == 2 && panel.remaining == nil, "Old status consumed the new task's speech")
        panel.receive(["type": "status", "id": "2", "text": "新任务", "busy": true])
        precondition(events.last?["id"] == "2" && events.last?["text"] == "打开新标签页")
        panel.cancel()
    }

    @MainActor private static func checkFollowupClock() {
        for start in [4.9, 5.1] {
            let speech = StubDictation()
            var events = [[String: String]]()
            var time: TimeInterval = 0
            let panel = PanelState(dictation: speech) { events.append($0) }
            panel.now = { time }
            panel.startDictation()
            let listen = speech.callbacks[0]
            listen(.ready)
            listen(.transcript("打开日历", final: true))
            panel.receive(["type": "status", "text": "已打开", "busy": false, "id": "9"])
            precondition(panel.remaining == 5 && !panel.canSwitch)
            time = 5.1
            listen(.activity(start, audible: true, confirmed: false))
            panel.refreshListening()
            listen(.activity(5.1, audible: true, confirmed: true))
            listen(.finishing)
            time = 9
            panel.refreshListening()
            listen(.transcript("后天呢", final: true))
            if start > 5 {
                precondition(!panel.dictating && events.count == 2 && events.last?["action"] == "end_listening")
                continue
            }
            precondition(panel.dictating && events.last?["type"] == "speech" && events.last?["capturedAt"] == "4.9")
            panel.receive(["type": "speech", "id": "9", "accepted": true, "utterance": events.last!["utterance"]!])
            precondition(panel.remaining == nil && panel.remotePhase == .executing)
            panel.receive(["type": "status", "id": "9", "busy": false, "text": "后天没有安排"])
            time = 14
            panel.refreshListening()
            precondition(!panel.dictating && panel.canSwitch && events.last?["action"] == "end_listening")
        }
    }

    @MainActor private static func checkEarlySpeech() {
        let speech = SimulatedSpeech()
        var events = [[String: String]]()
        var time: TimeInterval = 0
        let panel = PanelState(dictation: speech) { events.append($0) }
        panel.now = { time }
        panel.editDraft("打开表单")
        panel.submit()
        panel.receive(["type": "status", "id": "3", "text": "执行中", "busy": true])
        panel.startDictation()
        speech.feed(3, 4)
        speech.feed(12)
        panel.receive(["type": "status", "id": "3", "text": "执行完成", "busy": false])
        time = 6
        panel.refreshListening()
        precondition(panel.reply == "执行完成" && panel.dictating)
        speech.phrases[0].report(.transcript("改为明天", final: true))
        speech.phrases[0].report(.transcript("重复", final: true))
        precondition(events.count == 2 && events.last?["text"] == "改为明天")
        panel.receive(["type": "speech", "id": "3", "accepted": false, "utterance": events.last!["utterance"]!])
        panel.refreshListening()
        precondition(!panel.dictating && events.last?["action"] == "end_listening")
    }

    @MainActor private static func checkNewSession() {
        var events = [[String: String]]()
        let panel = PanelState(dictation: StubDictation()) { events.append($0) }
        panel.editDraft("旧任务")
        panel.submit()
        panel.newSession()
        precondition(events.count == 1)
        panel.receive(["type": "status", "id": "9", "busy": false, "text": "已完成"])
        panel.editDraft("未发送")
        panel.newSession()
        panel.newSession()
        panel.submit()
        precondition(events.count == 2 && events.last?["action"] == "new_session")
        precondition(!panel.canStart && !panel.canSwitch && panel.reply == "已完成")
        panel.receive(["type": "session", "request": "stale", "generation": "stale"])
        precondition(!panel.canStart)
        panel.receive(["type": "session", "request": events.last!["request"]!, "text": "暂不可用"])
        precondition(panel.canStart && panel.notice == "暂不可用" && panel.reply == "已完成")
        panel.newSession()
        panel.receive(["type": "session", "request": events.last!["request"]!, "generation": "B"])
        panel.receive(["type": "status", "id": "10", "busy": true, "text": "过期"])
        precondition(panel.canStart && panel.draft == "未发送" && panel.question.isEmpty && panel.notice.isEmpty)
        panel.submit()
        precondition(events.last?["generation"] == "B" && events.last?["text"] == "未发送")
        panel.receive(["type": "status", "generation": "B", "id": "1", "busy": false, "text": "新结果"])
        precondition(panel.reply == "新结果" && !panel.busy)
    }

    @MainActor private static func checkModelSwitching() {
        let microphone = Microphone { _ in fatalError("Switching models must not request microphone access") }
        var events = [[String: Any]]()
        let panel = PanelState(microphone: microphone, realtime: false) { events.append($0) }
        let models = [
            ["id": "a", "label": "普通一", "mode": "normal"], ["id": "b", "label": "普通二", "mode": "normal"],
            ["id": "c", "label": "实时一", "mode": "realtime"], ["id": "d", "label": "实时二", "mode": "realtime"]
        ]
        panel.receive(["type": "status", "busy": false, "text": "就绪", "models": models, "modelId": "a"])
        precondition(panel.modeHint.contains("普通一"), "The selected model name must come from the backend")
        precondition(panel.models.map(\.id) == ["a", "b", "c", "d"])
        panel.editDraft("草稿一")
        panel.automatic = false
        panel.switchModel("a")
        panel.switchModel("missing")
        panel.switchMode(realtime: true)
        precondition(events.isEmpty)

        func confirm(_ id: String, _ mode: String, _ generation: String) {
            let event = events.last!
            precondition(event["action"] as? String == "switch_model" && event["modelId"] as? String == id)
            panel.receive([
                "type": "mode", "request": event["request"]!, "mode": mode, "modelId": id, "generation": generation,
                "configured": true
            ])
            precondition(panel.canSwitch && panel.currentModel?.id == id && panel.realtime == (mode == "realtime"))
        }

        panel.switchModel("b")
        panel.switchModel("d")
        panel.submit()
        panel.receive(["type": "mode", "request": "old", "mode": "normal", "modelId": "b", "generation": "old"])
        precondition(events.count == 1 && panel.currentModel?.id == "a" && panel.draft == "草稿一")
        confirm("b", "normal", "B")
        precondition(panel.draft.isEmpty && panel.automatic && panel.reply.isEmpty)
        panel.receive(["type": "status", "busy": true, "text": "过期"])
        precondition(!panel.busy && panel.reply.isEmpty)
        panel.editDraft("草稿二")
        panel.switchModel("a")
        precondition(events.last?["generation"] as? String == "B")
        confirm("a", "normal", "A")
        precondition(panel.draft == "草稿一" && !panel.automatic)
        panel.switchModel("c")
        confirm("c", "realtime", "C")
        precondition(panel.draft.isEmpty && panel.automatic && panel.execute && !panel.globalInput)

        panel.editDraft("实时草稿")
        panel.globalInput = true
        panel.target = SharedWindow(app: "Calendar", title: "日历")
        panel.switchModel("d")
        panel.receive([
            "type": "mode", "request": events.last!["request"]!, "mode": "realtime", "modelId": "c", "generation": "C",
            "text": "目标模型不可用"
        ])
        precondition(panel.canStart && panel.currentModel?.id == "c" && panel.notice == "目标模型不可用")
        precondition(panel.target != nil && panel.globalInput && panel.execute && panel.draft == "实时草稿")
        panel.switchModel("d")
        confirm("d", "realtime", "D")
        precondition(panel.draft.isEmpty && panel.execute && !panel.globalInput && panel.target == nil)
        panel.receive(["type": "config", "generation": "C", "configured": false, "modelId": "c"])
        precondition(panel.canStart && panel.currentModel?.id == "d")
        panel.editDraft("当前任务")
        panel.submit()
        let task = events.last!
        panel.switchModel("c")
        precondition(events.last?["id"] as? String == task["id"] as? String && !panel.canSwitch)
        panel.receive(["type": "done", "generation": "D", "id": task["id"]!, "text": "已完成"])
        panel.switchModel("c")
        confirm("c", "realtime", "C2")
        precondition(panel.draft == "实时草稿" && panel.execute && panel.target == nil)
        panel.switchModel("b")
        confirm("b", "normal", "B2")
        precondition(panel.draft == "草稿二" && panel.reply.isEmpty)
    }

    @MainActor private static func checkModeSwitching() {
        let microphone = Microphone { _ in fatalError("Switching must not request microphone access") }
        var events = [[String: Any]]()
        let panel = PanelState(microphone: microphone, realtime: false) { events.append($0) }
        panel.editDraft("普通草稿")
        panel.automatic = false
        panel.switchMode(realtime: true)
        panel.switchMode(realtime: true)
        panel.submit()
        precondition(!panel.realtime && events.count == 1 && !panel.canSwitch)
        let first = events[0]["request"] as! String
        panel.receive(["type": "mode", "request": "old", "mode": "realtime", "generation": "old"])
        precondition(!panel.realtime && !panel.canSwitch)
        panel.receive(["type": "mode", "request": first, "mode": "normal", "text": "请检查配置"])
        precondition(!panel.realtime && panel.canSwitch && panel.draft == "普通草稿" && panel.notice.contains("配置"))
        panel.switchMode(realtime: true)
        let second = events[1]["request"] as! String
        panel.receive([
            "type": "mode", "request": second, "mode": "realtime", "generation": "A", "configured": true,
            "restricted": true, "text": "仅观察", "profile": "服务 A · 模型一"
        ])
        precondition(panel.realtime && panel.automatic && panel.draft.isEmpty && panel.restricted && !panel.execute)
        precondition(panel.realtimeProfile == "服务 A · 模型一")
        panel.execute = true
        panel.globalInput = true
        panel.editDraft("核对页面")
        panel.submit()
        let task = events[2]
        precondition(task["generation"] as? String == "A" && task["execute"] as? Bool == false)
        precondition(task["globalInput"] as? Bool == false && task["continuous"] as? Bool == false)
        panel.switchMode(realtime: false)
        precondition(events.count == 3 && !panel.canSwitch)
        panel.receive(["type": "done", "generation": "A", "id": task["id"]!, "text": "已核对"])
        panel.editDraft("实时草稿")
        panel.target = SharedWindow(app: "Calendar", title: "日历")
        panel.switchMode(realtime: false)
        panel.receive([
            "type": "mode", "request": events.last!["request"]!, "mode": "normal", "generation": "B", "text": "仅限原窗口"
        ])
        precondition(!panel.realtime && !panel.automatic && panel.draft == "普通草稿" && panel.reply.contains("原窗口"))
        precondition(panel.realtimeProfile.isEmpty && panel.configError.isEmpty)
        panel.receive(["type": "status", "text": "过期", "busy": true])
        precondition(!panel.busy && !panel.execute && !panel.globalInput && panel.target == nil)
        panel.switchMode(realtime: true)
        panel.receive([
            "type": "mode", "request": events.last!["request"]!, "mode": "realtime", "generation": "C",
            "configured": true, "profile": "服务 B · 模型二"
        ])
        panel.receive(["type": "config", "generation": "A", "configured": false, "configError": "过期"])
        precondition(panel.canStart && panel.draft == "实时草稿" && panel.target == nil)
        precondition(panel.realtimeProfile == "服务 B · 模型二" && panel.configError.isEmpty)
        panel.switchMode(realtime: false)
        panel.receive(["type": "mode", "request": events.last!["request"]!, "mode": "realtime", "text": "普通模式配置错误"])
        precondition(panel.realtime && panel.canStart && panel.notice == "普通模式配置错误")
        precondition(panel.realtimeProfile == "服务 B · 模型二")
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
        panel.finishDictation(sendText: false)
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
        let panel = PanelState(dictation: speech) { events.append($0) }
        panel.startDictation()
        let receive = speech.callbacks[0]
        receive(.ready)
        receive(.transcript("打开", final: false))
        precondition(events.isEmpty)
        receive(.transcript("打开计算器", final: true))
        precondition(events == [["type": "text", "text": "打开计算器"]], "Speak and pause should send once")
        panel.receive(["type": "status", "text": "正在打开", "busy": true, "id": "1"])
        precondition(panel.dictating && panel.phase == .listening && panel.draft.isEmpty)
        precondition(speech.cancelled == 0 && speech.callbacks.count == 1)
        receive(.transcript("改", final: false))
        receive(.transcript("改成", final: false))
        precondition(events.count == 1)
        panel.receive(["type": "status", "text": "已打开", "busy": false, "id": "1"])
        receive(.transcript("改成日历", final: true))
        precondition(events.count == 2 && events.last?["type"] == "speech" && events.last?["text"] == "改成日历")
        precondition(events.last?["id"] == "1" && events.last?["pcm"] == nil)
        panel.receive(["type": "speech", "accepted": true, "utterance": events.last!["utterance"]!, "id": "1"])
        precondition(panel.phase == .listening && panel.draft.isEmpty)
        panel.cancel()
        receive(.transcript("取消后", final: true))
        precondition(events.count == 3 && events.last == ["type": "stop"] && !panel.dictating)
    }

    @MainActor private static func checkManualSendThenPause() {
        let speech = SimulatedSpeech()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) { events.append($0) }
        panel.startDictation()
        speech.feed(2, 1)
        panel.finishDictation(sendText: true)
        let first = speech.phrases[0]
        precondition(first.finishes == 1 && panel.phase == .submitting && events.isEmpty)
        first.report(.transcript("打开日历", final: true))
        panel.receive(["type": "status", "text": "已打开", "busy": false, "id": "1"])
        precondition(panel.phase == .listening && panel.dictating)
        speech.feed(3, 2)
        speech.feed(12)
        let second = speech.phrases[1]
        precondition(second.finishes == 1 && events.count == 1)
        second.report(.transcript("下个月", final: true))
        precondition(events.first == ["type": "text", "text": "打开日历"])
        precondition(events.count == 2 && events[1]["type"] == "speech" && events[1]["text"] == "下个月")
        precondition(events[1]["id"] == "1")
        panel.receive(["type": "speech", "id": "1", "utterance": events[1]["utterance"]!, "accepted": true])
        precondition(panel.phase == .listening && panel.dictating)
        panel.finishDictation(sendText: false)
        precondition(!panel.dictating && panel.phase == .executing)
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
        panel.receive(["type": "status", "busy": false, "text": "已停止", "id": "2"])
        speech.feed(4, 3)
        let second = speech.phrases[1]
        second.report(.transcript("下个月", final: true))
        roomNoise(12)
        precondition(events.count == 3 && events.last == ["type": "text", "text": "下个月"] && panel.dictating)
        panel.cancel()
    }

    @MainActor private static func checkStopWhileListening() {
        let speech = StubDictation()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) { events.append($0) }
        panel.startDictation()
        let listen = speech.callbacks[0]
        listen(.ready)
        listen(.transcript("打开日历", final: true))
        panel.receive(["type": "status", "busy": true, "text": "正在打开", "id": "1"])
        panel.interrupt()
        panel.interrupt()
        precondition(panel.dictating && events.count == 2 && events.last == ["type": "stop"])
        listen(.transcript("打开备忘录", final: true))
        precondition(events.last == ["type": "text", "text": "打开备忘录"])
        panel.receive(["type": "status", "busy": false, "text": "已停止", "id": "2"])
        precondition(panel.remotePhase == .executing && panel.remaining == nil)
        panel.receive(["type": "status", "busy": true, "text": "正在打开", "id": "3"])
        listen(.transcript("还没说完", final: false))
        panel.finishDictation(sendText: false)
        listen(.transcript("不能发送", final: true))
        precondition(events.count == 4 && events.last == ["action": "end_listening", "id": "3"])
        precondition(panel.phase == .executing && !panel.dictating && panel.draft == "还没说完")
        panel.cancel()
    }

    @MainActor private static func checkAudioBoundaries() {
        let speech = SimulatedSpeech()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) { events.append($0) }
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
        panel.finishDictation(sendText: true)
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
        panel.finishDictation(sendText: true)
        third.report(.transcript("改用日历", final: true))
        precondition(events.count == 1)
        panel.receive(["type": "status", "id": "1", "text": "已接收", "busy": true])
        precondition(events.last?["type"] == "speech" && events.last?["text"] == "改用日历")
        panel.receive(["type": "speech", "accepted": true, "utterance": events.last!["utterance"]!, "id": "1"])
        speech.feed(610)
        precondition(events.count == 2 && panel.dictating && speech.phrases.count == 3)
        speech.feed(2, 5)
        speech.feed(12)
        panel.finishDictation(sendText: false)
        let last = speech.phrases[3]
        last.report(.transcript("不应打断日历", final: false))
        last.report(.transcript("不应发送", final: true))
        precondition(last.cancelled && !panel.dictating && panel.phase == .executing && events.count == 3)
        panel.receive(["type": "status", "text": "完成", "busy": false])
        panel.startDictation()
        speech.feed(1, 6)
        panel.finishDictation(sendText: true)
        precondition(speech.phrases.count == 5 && speech.phrases[4].chunks == [6])
        speech.phrases[4].report(.transcript("", final: true))
        precondition(events.count == 3 && panel.dictating)
        speech.feed(600, 7)
        precondition(!panel.dictating && events.count == 3 && panel.notice.contains("上限"))
    }

    @MainActor private static func checkEarlyFinalAndTimeout() {
        let speech = SimulatedSpeech()
        var events = [[String: String]]()
        let panel = PanelState(dictation: speech) { events.append($0) }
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
        panel.finishDictation(sendText: false)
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
