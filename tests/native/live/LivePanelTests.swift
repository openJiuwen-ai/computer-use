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

@main struct LivePanelTests {
    @MainActor static func main() async {
        await checkSpeechPermission()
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
        precondition(events.count == 6 && events.last == stop && speech.callbacks.count == 1)
        panel.receive(["type": "status", "text": "已停止", "busy": false])
        let first = speech.callbacks[0]
        first(.ready)
        first(.transcript("改成", final: false))
        precondition(panel.phase == .listening && panel.draft == "改成")
        first(.transcript("改成蓝色", final: false))
        precondition(panel.draft == "改成蓝色" && events.count == 6)
        panel.finishDictation(sendText: true)
        precondition(speech.finished == 1 && events.count == 6)
        first(.transcript("改成蓝色标题", final: true))
        precondition(events.last == ["type": "text", "text": "改成蓝色标题"])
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
        precondition(events.count == beforeCancel && panel.draft.isEmpty)
        panel.startDictation()
        let edit = speech.callbacks[6]
        edit(.ready)
        panel.finishDictation(sendText: false)
        edit(.transcript("只编辑", final: true))
        precondition(events.count == beforeCancel && panel.draft == "只编辑" && panel.canStart)
        panel.startDictation()
        let empty = speech.callbacks[7]
        empty(.ready)
        panel.finishDictation(sendText: true)
        empty(.transcript("  ", final: true))
        precondition(events.count == beforeCancel && !panel.notice.isEmpty)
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
