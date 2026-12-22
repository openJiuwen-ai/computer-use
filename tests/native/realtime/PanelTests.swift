// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

@main struct PanelTests {
    @MainActor static func main() {
        var pause = RealtimePause()
        func feed(_ n: Int, _ rms: Float, automatic: Bool = true) -> RealtimePause.Decision {
            var result = RealtimePause.Decision.listen
            for _ in 0..<n { result = pause.accept(samples: 1600, rms: rms, automatic: automatic) }
            return result
        }
        precondition(feed(1, 0.1) == .listen)
        precondition(feed(13, 0) == .listen)
        precondition(feed(2, 0.08) == .listen)
        precondition(feed(11, 0.002) == .listen)
        precondition(feed(1, 0.002) == .submit)
        pause = RealtimePause()
        precondition(feed(120, 0) == .discard)
        pause = RealtimePause()
        precondition(feed(599, 0.05, automatic: false) == .listen)
        precondition(feed(1, 0.01, automatic: false) == .submit)

        var events: [[String: Any]] = []
        var requests = 0
        let mic = Microphone { _ in requests += 1 }
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.editDraft("观察窗口")
        panel.start(voice: false)
        precondition(events.isEmpty)
        panel.receive(["type": "config", "configured": true])
        let longTask = String(repeating: "文", count: 90000)
        panel.editDraft(longTask)
        panel.start(voice: false)
        precondition(events.isEmpty && !panel.busy && panel.draft == longTask && !panel.notice.isEmpty)
        panel.editDraft("观察窗口")
        panel.start(voice: false)
        panel.start(voice: true)
        precondition(events.count == 1 && events[0]["execute"] as? Bool == false)
        let first = events[0]["id"] as! String
        panel.receive(["type": "ready", "id": first])
        panel.receive(["type": "text", "id": first, "text": "测试"])
        panel.receive(["type": "done", "id": first, "calls": 0])
        precondition(panel.reply == "测试" && !panel.busy && requests == 0)
        panel.start(voice: true)
        let second = events[1]["id"] as! String
        panel.receive(["type": "ready", "id": first])
        precondition(requests == 0)
        panel.receive(["type": "ready", "id": second])
        precondition(requests == 1)
        panel.cancel()
        panel.receive(["type": "ready", "id": second])
        precondition(panel.phase == .stopping && requests == 1)
        panel.receive(["type": "cancelled", "id": second, "calls": 1])
        precondition(panel.notice.contains("核对") && !panel.busy)
        checkOutcomes(panel) { events.last!["id"] as! String }
    }

    @MainActor static func checkOutcomes(_ panel: PanelState, currentID: () -> String) {
        panel.execute = true
        func begin() -> String {
            panel.editDraft("打开应用并预约会议")
            panel.start(voice: false)
            let id = currentID()
            panel.receive(["type": "text", "id": id, "text": "我来打开它。"])
            panel.receive(["type": "checking", "id": id])
            precondition(panel.phase.rawValue == "核对中" && panel.busy)
            return id
        }

        let id = begin()
        panel.receive(["type": "executing", "id": id])
        precondition(panel.phase == .executing)
        panel.receive([
            "type": "done", "id": id, "outcome": "completed", "text": "已看到预约记录。", "calls": 3, "frames": 1,
            "corrections": 2
        ])
        precondition(!panel.busy && panel.notice.isEmpty && panel.reply == "已看到预约记录。")
        precondition(panel.summary.contains("模型核对") && panel.summary.contains("2 次纠偏"))

        for (outcome, label) in [("needs_input", "待补充"), ("blocked", "受阻"), ("answered", "已回答")] {
            let next = begin()
            panel.receive(["type": "done", "id": next, "outcome": outcome, "text": "答复", "corrections": 0])
            precondition(panel.reply == "答复" && panel.summary.contains(label))
            precondition(!panel.summary.contains("纠偏") && !panel.summary.contains("完成"))
        }

        let uncertain = begin()
        panel.receive(["type": "text", "id": uncertain, "text": "已完成"])
        panel.receive(["type": "done", "id": uncertain, "outcome": "unverified", "calls": 1])
        precondition(panel.notice.contains("未核实") && panel.reply.isEmpty && !panel.summary.contains("完成"))

        let partial = begin()
        panel.receive(["type": "done", "id": partial, "outcome": "unverified", "text": "只读到了应用列表。"])
        precondition(panel.notice.contains("未核实") && panel.reply == "只读到了应用列表。")

        let failed = begin()
        panel.receive(["type": "text", "id": failed, "text": "已完成"])
        panel.receive(["type": "error", "id": failed, "text": "已断开", "calls": 1])
        precondition(panel.reply.isEmpty && panel.notice.contains("已断开"))

        let stopped = begin()
        panel.cancel()
        panel.receive(["type": "checking", "id": stopped])
        precondition(panel.phase == .stopping)
        panel.receive(["type": "cancelled", "id": stopped, "calls": 1])
        precondition(!panel.busy && panel.reply.isEmpty && panel.notice.contains("核对"))
    }
}
