// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

@main struct PanelTests {
    @MainActor static func main() {
        var pause = SpeechPause()
        func feed(_ n: Int, _ rms: Float, automatic: Bool = true) -> SpeechPause.Decision {
            var result = SpeechPause.Decision.listen
            for _ in 0..<n { result = pause.accept(samples: 1600, rms: rms, automatic: automatic) }
            return result
        }
        precondition(feed(1, 0.1) == .listen)
        precondition(feed(13, 0) == .listen)
        precondition(feed(2, 0.08) == .listen)
        precondition(feed(11, 0.002) == .listen)
        precondition(feed(1, 0.002) == .submit)
        pause = SpeechPause()
        precondition(feed(120, 0) == .discard)
        pause = SpeechPause()
        precondition(feed(599, 0.05, automatic: false) == .listen)
        precondition(feed(1, 0.01, automatic: false) == .submit)

        var events: [[String: Any]] = []
        var requests = 0
        let mic = Microphone { _ in requests += 1 }
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.draft = "观察窗口"
        panel.start(voice: false)
        precondition(events.isEmpty)
        panel.receive(["type": "config", "configured": true])
        let longTask = String(repeating: "文", count: 90000)
        panel.draft = longTask
        panel.start(voice: false)
        precondition(events.isEmpty && !panel.busy && panel.draft == longTask && !panel.notice.isEmpty)
        panel.draft = "观察窗口"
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
    }
}
