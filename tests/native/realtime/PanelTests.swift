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
    var starts = 0

    func start(
        onChunk: @escaping (Data, Float) -> Void, onError: @escaping (String) -> Void, onReady: @escaping () -> Void
    ) {
        precondition(chunk == nil)
        starts += 1
        chunk = onChunk
        fail = onError
        onReady()
    }

    func flushAvailable() {
        if let data = tail {
            tail = nil
            chunk?(data, 0)
        }
    }

    func stop() {
        flushAvailable()
        chunk = nil
    }

    func feed(_ value: UInt8, count: Int = 1) {
        for _ in 0..<count { chunk?(Data(repeating: value, count: 3200), value == 0 ? 0 : 0.1) }
    }
}

@main struct PanelTests {
    @MainActor static func main() {
        checkDesktopDefaults()
        checkAutoVision()
        checkFirstFrameRecovery()
        checkForegroundIdentity()
        checkPendingWindowCancellation()
        checkStreamingDuringFirstPhrase()
        checkPauseAndLimit()
        checkNativeEndpoint(delayed: false)
        checkNativeEndpoint(delayed: true)
        checkManualNativeEndpoint()
        checkQuietSpeaker()
        var events: [[String: Any]] = []
        var requests = 0
        let mic = Microphone { _ in requests += 1 }
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.makeVoiceDetector = { _ in nil }
        panel.editDraft("观察窗口")
        panel.start(voice: false)
        precondition(events.isEmpty)
        panel.receive(["type": "config", "configured": false, "configError": "请设置测试服务的密钥。"])
        precondition(!panel.canStart && panel.configError == "请设置测试服务的密钥。")
        panel.receive(["type": "config", "configured": true, "profile": "OpenAI · gpt-realtime"])
        precondition(panel.realtimeProfile == "OpenAI · gpt-realtime" && panel.configError.isEmpty)
        precondition(panel.modeHint.contains("OpenAI · gpt-realtime"), "The selected model should be identifiable")
        let longTask = String(repeating: "文", count: 90000)
        panel.editDraft(longTask)
        panel.start(voice: false)
        precondition(events.isEmpty && !panel.busy && panel.draft == longTask && !panel.notice.isEmpty)
        panel.editDraft("观察窗口")
        panel.start(voice: false)
        panel.start(voice: true)
        precondition(events.count == 1 && events[0]["execute"] as? Bool == true)
        precondition(events[0]["globalInput"] as? Bool == false && events[0]["window"] as? String == "")
        precondition(events[0]["profile"] == nil && events[0]["configError"] == nil)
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
        checkNoisyEndpoint(native: false)
        checkNoisyEndpoint(native: true)
        checkFirstSpeech()
        checkSilentStart()
        checkStoppedStart()
        checkVoiceFollowup()
        checkNewSessionDuringFollowup()
        checkMonitorLifecycle()
        checkCancelledCorrection()
        checkRepeatedFollowup()
        checkNativeActivity()
        checkDeadline()
        checkResultDuringSpeech()
    }

    @MainActor static func checkDesktopDefaults() {
        for restricted in [false, true] {
            var events: [[String: Any]] = []
            let panel = PanelState(microphone: TestMicrophone()) { events.append($0) }
            let config: [String: Any] = ["type": "config", "configured": true, "restricted": restricted]
            panel.receive(config)
            precondition(panel.restricted == restricted && panel.execute == !restricted)
            precondition(!panel.globalInput && panel.target == nil && events.isEmpty)
            precondition(panel.windowHint == (restricted ? "未共享画面" : "先发前台 · 跟随目标"))
            panel.start(voice: true)
            let start = events[0]
            precondition(start["execute"] as? Bool == !restricted && start["globalInput"] as? Bool == false)
            precondition(start["autoWindow"] as? Bool == !restricted)
            panel.receive(["type": "done", "id": start["id"]!, "text": "完成"])
            panel.execute = false
            panel.receive(config)
            panel.newSession()
            panel.receive(["type": "session", "request": events.last!["request"]!, "generation": "fresh"])
            panel.editDraft("仅观察")
            panel.submit()
            precondition(events.last?["execute"] as? Bool == false && panel.restricted == restricted)
        }
    }

    @MainActor static func checkAutoVision() {
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: TestMicrophone()) { events.append($0) }
        panel.receive(["type": "config", "configured": true, "canActEarly": true])
        var captures = 0
        panel.foregroundWindow = { complete in
            captures += 1
            complete(.success((.init(pid: 18, name: "Editor", launch: nil), .init(number: 37, title: "Draft"))))
        }
        panel.editDraft("查看日程")
        panel.submit()
        let id = events[0]["id"]!
        precondition(events[0]["frontApp"] as? String == "Editor" && events[0]["frontTitle"] as? String == "Draft")
        precondition(events[0]["frontPid"] as? Int32 == 18 && events[0]["frontWindow"] as? UInt32 == 37)
        panel.receive(["type": "vision", "id": id, "state": "sent", "app": "Calendar", "frames": 2])
        precondition(panel.windowHint == "Calendar · 已发 2 帧")
        panel.receive(["type": "vision", "id": id, "state": "unavailable", "frames": 2])
        precondition(panel.windowHint.contains("采集失败"))
        panel.receive(["type": "vision", "id": id, "state": "unavailable", "frames": 2,
                       "reason": "no_visible_windows"])
        precondition(panel.windowHint.contains("窗口不可见"))
        panel.receive(["type": "vision", "id": id, "state": "sent", "frames": 3, "source": "fallback"])
        precondition(panel.windowHint.contains("工具截图"))
        panel.receive(["type": "done", "id": id, "outcome": "unverified", "calls": 4, "frames": 2,
                       "detail": "第 4 步查询窗口失败。", "visionState": "unavailable"])
        precondition(panel.notice.contains("第 4 步查询窗口失败") && panel.notice.contains("画面"))
        panel.autoWindow = false
        panel.editDraft("不发画面")
        panel.submit()
        precondition(captures == 1 && events.last!["autoWindow"] as? Bool == false)
        panel.receive(["type": "done", "id": events.last!["id"]!, "text": "完成"])
        panel.autoWindow = true
        panel.list("Editor")
        panel.receive(["type": "list", "app": "Editor", "items": ["Fixed"], "windowKeys": ["Fixed": "old"]])
        panel.target = SharedWindow(app: "Editor", title: "Fixed")
        panel.list("Editor")
        precondition(events.last!["windowKey"] as? String == "old")
        panel.receive(["type": "list", "app": "Editor", "items": ["Fixed"], "windowKeys": ["Fixed": "new"]])
        panel.start(voice: true)
        precondition(events.last!["windowKey"] as? String == "old")
        precondition(captures == 1 && events.last!["window"] as? String == "Fixed")
        precondition(events.last!["autoWindow"] as? Bool == false)
    }

    @MainActor static func checkFirstFrameRecovery() {
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: TestMicrophone()) { events.append($0) }
        panel.receive(["type": "config", "configured": true])
        panel.editDraft("查看日程")
        panel.submit()
        let id = events[0]["id"]!
        panel.receive(["type": "vision", "id": id, "state": "unavailable", "frames": 0,
                       "reason": "panel_foreground"])
        precondition(panel.windowHint.contains("首帧") && panel.windowHint.contains("悬浮窗"))
        panel.receive(["type": "vision", "id": id, "state": "sent", "frames": 1, "recovered": true])
        precondition(panel.windowHint.contains("恢复") && panel.windowHint.contains("已发 1 帧"))
        panel.receive(["type": "done", "id": id, "outcome": "partial", "text": "已查看部分日程",
                       "detail": "还有未核实内容。", "calls": 2, "frames": 1])
        precondition(panel.summary.contains("部分完成") && panel.reply == "已查看部分日程")
        precondition(panel.notice.contains("未核实"))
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

    @MainActor static func checkPendingWindowCancellation() {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        var pending: ForegroundTracker.Completion?
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.receive(["type": "config", "configured": true])
        panel.foregroundWindow = { pending = $0 }
        panel.editDraft("查看日程")
        panel.submit()
        precondition(panel.busy && events.isEmpty)
        let late = pending
        panel.cancel()
        precondition(!panel.busy && panel.draft == "查看日程")
        panel.start(voice: true)
        late?(.failure(.changed))
        precondition(events.isEmpty && panel.busy)
        pending?(.failure(.panel))
        precondition(events.count == 1 && events[0]["frontFailure"] as? String == "panel_foreground")
        precondition(events[0]["frontPid"] == nil && events[0]["frontWindow"] == nil && mic.starts == 0)
    }

    @MainActor static func checkStreamingDuringFirstPhrase() {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.makeVoiceDetector = { _ in nil }
        panel.receive(["type": "config", "configured": true, "canActEarly": true])
        panel.start(voice: true)
        let id = events[0]["id"]!
        panel.receive(["type": "ready", "id": id])
        mic.feed(1, count: 3)
        let count = events.count
        for kind in ["thinking", "responding", "executing", "text", "replanning", "tool_finished"] {
            panel.receive(["type": kind, "id": id, "text": "正在筛选"])
            if kind == "replanning" {
                precondition(panel.toolRunning && panel.reply == "正在筛选")
            }
            mic.feed(1)
        }
        precondition(events.count == count + 6, "Early tool feedback must not interrupt first-phrase audio")
        precondition(panel.canActEarly && !panel.toolRunning)
        panel.finishVoice()
        precondition(events.last?["action"] as? String == "finish" && panel.monitor == .armed)
        panel.cancel()
    }

    @MainActor static func checkPauseAndLimit() {
        for automatic in [true, false] {
            let mic = TestMicrophone()
            var events: [[String: Any]] = []
            let panel = PanelState(microphone: mic) { events.append($0) }
            panel.makeVoiceDetector = { _ in nil }
            panel.automatic = automatic
            panel.receive(["type": "config", "configured": true])
            panel.start(voice: true)
            panel.receive(["type": "ready", "id": events[0]["id"]!])
            mic.feed(1)
            mic.feed(0, count: 13)
            precondition(events.count == 1)
            mic.feed(1, count: 2)
            mic.feed(0, count: automatic ? 11 : 596)
            precondition(panel.phase == .listening)
            mic.feed(0)
            precondition(events.last?["action"] as? String == "finish")
            panel.cancel()
        }
    }

    @MainActor static func checkNativeEndpoint(delayed: Bool) {
        let mic = TestMicrophone()
        var detectors: [TestDetector] = []
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.makeVoiceDetector = { callback in
            let detector = TestDetector()
            detector.emit = callback
            detectors.append(detector)
            return detector
        }
        panel.receive(["type": "config", "configured": true])
        panel.start(voice: true)
        let id = events[0]["id"] as! String
        panel.receive(["type": "ready", "id": id])
        mic.feed(1, count: 3)
        let first = detectors[0]
        first.speech()
        mic.feed(0, count: 10)
        first.speech()  // A quiet continuation resets the pause even at low RMS.
        mic.feed(0, count: 4)
        first.emit?(.silence(from: 0, through: first.samples))
        mic.feed(1)
        precondition(panel.phase == .listening, "Stale silence must not cut off later words")
        first.speech()
        let start = first.samples
        mic.feed(1, count: 6)
        first.emit?(.silence(from: start, through: first.samples))
        mic.feed(1, count: 6)
        precondition(panel.phase == .listening, "A short non-speech range cannot end the phrase")
        let end = first.samples
        if delayed { mic.feed(1) }
        first.emit?(.silence(from: start + 9600, through: end))
        precondition(first.stopped && panel.monitor == .armed && events.last?["action"] as? String == "finish")
        panel.receive(["type": "executing", "id": id])
        precondition(!panel.canActEarly && panel.toolRunning)
        mic.feed(2, count: 3)
        first.emit?(.speech(through: first.samples + 1600))
        precondition(panel.monitor == .armed)
        detectors[1].speech()
        precondition(panel.hearingFollowup)
        detectors[1].emit?(.unavailable)
        for _ in 0..<12 { mic.chunk?(Data(count: 3200), 0.012) }
        precondition(events.last?["action"] as? String == "speech_finish" && panel.phase == .executing)
        precondition(events.filter { $0["action"] as? String == "speech_start" }.count == 1)
        panel.cancel()
    }

    @MainActor static func checkQuietSpeaker() {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        let detector = TestDetector()
        panel.makeVoiceDetector = { callback in
            detector.emit = callback
            return detector
        }
        panel.receive(["type": "config", "configured": true])
        panel.start(voice: true)
        panel.receive(["type": "ready", "id": events[0]["id"]!])
        for _ in 0..<4 { mic.chunk?(Data(count: 3200), 0.04) }
        detector.speech()
        for _ in 0..<8 { mic.chunk?(Data(count: 3200), 0.012) }
        detector.speech()
        for _ in 0..<11 { mic.chunk?(Data(count: 3200), 0.012) }
        precondition(panel.phase == .listening, "Continued native speech must postpone submission")
        mic.chunk?(Data(count: 3200), 0.012)
        precondition(events.last?["action"] as? String == "finish", "Quiet voice above background never finished")
        panel.cancel()
    }

    @MainActor static func checkManualNativeEndpoint() {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        let detector = TestDetector()
        panel.makeVoiceDetector = { callback in
            detector.emit = callback
            return detector
        }
        panel.automatic = false
        panel.receive(["type": "config", "configured": true])
        panel.start(voice: true)
        panel.receive(["type": "ready", "id": events[0]["id"]!])
        mic.feed(1, count: 3)
        detector.speech()
        mic.feed(0, count: 13)
        detector.emit?(.silence(from: 4800, through: detector.samples))
        precondition(panel.phase == .listening)
        panel.finishVoice()
        precondition(events.last?["action"] as? String == "finish")
        panel.cancel()
    }

    @MainActor static func checkNoisyEndpoint(native: Bool) {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        let detector = TestDetector()
        panel.makeVoiceDetector = { callback in
            guard native else { return nil }
            detector.emit = callback
            return detector
        }
        panel.receive(["type": "config", "configured": true])
        panel.start(voice: true)
        let id = events[0]["id"] as! String
        panel.receive(["type": "ready", "id": id])
        mic.feed(1, count: 3)
        if native {
            detector.speech()
            precondition(!detector.stopped, "Voice detection must continue through the end of speech")
        }
        for i in 0..<12 {
            precondition(panel.phase == .listening)
            mic.chunk?(Data(count: 3200), i == 9 ? 0.015 : 0.012)
        }
        precondition(events.last?["action"] as? String == "finish", "Room noise prevented the realtime endpoint")
        panel.receive(["type": "thinking", "id": id])
        if !native {
            for _ in 0..<15 { mic.chunk?(Data(count: 3200), 0.012) }
            precondition(panel.monitor == .armed, "Room noise must not start another utterance")
        }
        panel.cancel()
    }

    @MainActor static func checkFirstSpeech() {
        let mic = TestMicrophone()
        let detector = TestDetector()
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.makeVoiceDetector = { callback in
            detector.emit = callback
            return detector
        }
        panel.receive(["type": "config", "configured": true])
        panel.start(voice: true)
        let id = events[0]["id"] as! String
        panel.receive(["type": "ready", "id": id])
        mic.feed(9, count: 6)
        mic.feed(0, count: 16)
        panel.finishVoice()
        precondition(events.count == 1, "No audio or finish before first voice detection")
        mic.feed(255, count: 9)
        precondition(events.count == 1)
        detector.speech()
        precondition(!detector.stopped && panel.phase == .listening && events.count > 1)
        let count = events.count
        detector.speech()
        mic.feed(7)
        precondition(events.count == count + 1)
        let audio = events.compactMap { $0["pcm"] as? String }.reduce(Data()) { $0 + Data(base64Encoded: $1)! }
        let words = Data(repeating: 255, count: 9 * 3200) + Data(repeating: 7, count: 3200)
        precondition(audio == Data(count: 3200) + words)
        precondition(events.allSatisfy { panelFrame($0) != nil })
        panel.cancel()
    }

    @MainActor static func checkSilentStart() {
        for automatic in [true, false] {
            let mic = TestMicrophone()
            let detector = TestDetector()
            var events: [[String: Any]] = []
            let panel = PanelState(microphone: mic) { events.append($0) }
            panel.makeVoiceDetector = { callback in
                detector.emit = callback
                return detector
            }
            panel.automatic = automatic
            panel.receive(["type": "config", "configured": true])
            panel.start(voice: true)
            let id = events[0]["id"] as! String
            panel.receive(["type": "ready", "id": id])
            mic.feed(0, count: automatic ? 119 : 599)
            panel.finishVoice()
            precondition(events.count == 1)
            mic.feed(0)
            detector.speech()
            precondition(events.compactMap { $0["action"] as? String } == ["start", "cancel"])
            precondition(detector.stopped && mic.chunk == nil)
            panel.receive(["type": "cancelled", "id": id])
            precondition(!panel.busy && panel.notice.contains("未检测"))
        }
    }

    @MainActor static func checkStoppedStart() {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        let stale = TestDetector()
        panel.makeVoiceDetector = { callback in
            stale.emit = callback
            return stale
        }
        panel.receive(["type": "config", "configured": true])
        panel.start(voice: true)
        let first = events[0]["id"] as! String
        panel.receive(["type": "ready", "id": first])
        mic.feed(9, count: 4)
        mic.tail = Data([7, 8])
        panel.cancel()
        panel.receive(["type": "cancelled", "id": first])
        panel.makeVoiceDetector = { _ in nil }
        panel.start(voice: true)
        panel.receive(["type": "ready", "id": events.last!["id"] as! String])
        stale.speech()
        mic.feed(0, count: 4)
        mic.feed(2)
        precondition(events.compactMap { $0["action"] as? String } == ["start", "cancel", "start"])
        mic.feed(2)
        let audio = Data(base64Encoded: events.last!["pcm"] as! String)!
        precondition(audio == Data(count: 3200) + Data(repeating: 2, count: 6400))
        panel.cancel()
    }

    @MainActor static func checkVoiceFollowup() {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.makeVoiceDetector = { _ in nil }
        panel.receive(["type": "config", "configured": true])
        panel.execute = true
        panel.target = SharedWindow(app: "Editor", title: "Notes")
        precondition(panel.windowHint == "已选 Editor")
        panel.start(voice: true)
        precondition(panel.windowHint == "等待首帧")
        let old = events.first!["id"] as! String
        panel.receive(["type": "ready", "id": old])
        mic.feed(1, count: 3)
        mic.feed(0, count: 12)
        precondition(events.last!["action"] as? String == "finish")
        panel.receive(["type": "executing", "id": old])
        precondition(mic.chunk != nil, "The microphone closed during desktop execution")
        let before = events.count
        mic.feed(0, count: 130)
        mic.feed(9)
        mic.feed(0, count: 4)
        precondition(events.count == before)
        mic.feed(2)
        mic.feed(3)
        precondition(events[before]["action"] as? String == "speech_start", "Speech alone must not cancel the task")
        precondition(panel.phase == .executing)
        mic.feed(4)
        mic.feed(0, count: 12)
        panel.receive(["type": "checking", "id": old])
        precondition(panel.phase == .checking && panel.monitor == .armed && mic.starts == 1)
        precondition(events.allSatisfy { $0["id"] as? String == old && $0["action"] as? String != "cancel" })
        let audio = events.filter { $0["action"] as? String == "speech_audio" }
        let pcm = audio.reduce(Data()) { $0 + Data(base64Encoded: $1["pcm"] as! String)! }
        let voiced = [2, 3, 4].reduce(Data()) { $0 + Data(repeating: UInt8($1), count: 3200) }
        precondition(pcm.range(of: voiced) != nil && !pcm.contains(9) && !pcm.contains(1))
        precondition(events.last!["action"] as? String == "speech_finish")
        let phrase = events[before]["utterance"] as! String
        precondition(events[before...].allSatisfy { $0["utterance"] as? String == phrase })
        panel.receive(["type": "speech", "id": old, "accepted": true, "utterance": phrase, "text": "已追加"])
        precondition(panel.notice == "已追加" && panel.phase == .checking)
        panel.receive(["type": "done", "id": old, "text": "已完成", "outcome": "answered"])
        precondition(mic.chunk == nil && !panel.busy && panel.reply == "已完成")
    }

    @MainActor static func checkNewSessionDuringFollowup() {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.makeVoiceDetector = { _ in nil }
        panel.receive(["type": "config", "configured": true, "canActEarly": true])
        panel.execute = true
        panel.target = SharedWindow(app: "Editor", title: "Notes")
        panel.start(voice: true)
        let id = events[0]["id"]!
        panel.receive(["type": "ready", "id": id])
        mic.feed(1, count: 3)
        mic.feed(0, count: 12)
        panel.receive(["type": "executing", "id": id])
        panel.newSession()
        precondition(events.last?["action"] as? String == "finish" && mic.chunk != nil)
        panel.receive(["type": "result", "id": id, "text": "完成"])
        precondition(panel.canNewSession && panel.remaining != nil)
        panel.newSession()
        precondition(events.last?["action"] as? String == "end_listening" && mic.chunk == nil)
        precondition(panel.remaining == nil && !panel.canStart && !panel.canNewSession)
        panel.receive(["type": "done", "id": id, "text": "完成"])
        precondition(events.last?["action"] as? String == "new_session" && panel.reply == "完成")
        panel.receive(["type": "session", "request": events.last!["request"]!, "generation": "fresh"])
        precondition(panel.canStart && panel.question.isEmpty && panel.reply.isEmpty && panel.summary.isEmpty)
        precondition(panel.target?.title == "Notes" && panel.execute && !panel.globalInput && panel.canActEarly)
        panel.start(voice: true)
        precondition(events.last?["generation"] as? String == "fresh")
        panel.receive(["type": "done", "id": id, "text": "过期"])
        precondition(panel.phase == .connecting && panel.reply.isEmpty)
    }

    @MainActor static func checkMonitorLifecycle() {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.makeVoiceDetector = { _ in nil }
        panel.receive(["type": "config", "configured": true])
        panel.editDraft("看一下窗口")
        panel.submit()
        let id = events[0]["id"] as! String
        panel.receive(["type": "ready", "id": id])
        panel.receive(["type": "thinking", "id": id])
        precondition(panel.canMonitor && mic.starts == 0)
        panel.toggleMonitor()
        let stale = mic.chunk
        panel.toggleMonitor()
        precondition(mic.chunk == nil && panel.busy)
        precondition(events.compactMap { $0["action"] as? String } == ["start", "monitor_on", "end_listening"])
        panel.toggleMonitor()
        stale?(Data(count: 6400), 0.1)
        precondition(events.count == 4 && panel.monitor == .armed)
        panel.receive(["type": "responding", "id": id])
        mic.feed(5, count: 2)
        precondition(panel.hearingFollowup && mic.starts == 2)
        mic.fail?("设备变化")
        precondition(
            mic.chunk == nil && panel.phase == .responding
                && events.suffix(2).compactMap { $0["action"] as? String } == ["speech_abort", "end_listening"])
        precondition(panel.notice == "设备变化" && panel.busy)
        panel.receive(["type": "done", "id": id, "text": "答复"])
        precondition(!panel.busy)
    }

    @MainActor static func checkCancelledCorrection() {
        for submitted in [false, true] {
            let mic = TestMicrophone()
            var events: [[String: Any]] = []
            let panel = PanelState(microphone: mic) { events.append($0) }
            panel.makeVoiceDetector = { _ in nil }
            panel.receive(["type": "config", "configured": true])
            panel.start(voice: true)
            let old = events[0]["id"] as! String
            panel.receive(["type": "ready", "id": old])
            mic.feed(1, count: 2)
            mic.feed(0, count: 12)
            panel.receive(["type": "checking", "id": old])
            mic.feed(2, count: 2)
            if submitted { panel.finishVoice() }
            let before = events.count
            panel.cancel()
            panel.receive([
                "type": "speech", "id": old, "accepted": true, "text": "追加",
                "utterance": events[before - 1]["utterance"]!
            ])
            panel.receive(["type": "cancelled", "id": old])
            precondition(mic.chunk == nil && !panel.busy && events.count == before + 1)
            precondition(events.last!["action"] as? String == "cancel" && panel.notice == "已停止。")
        }
    }

    @MainActor static func checkRepeatedFollowup() {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.makeVoiceDetector = { _ in nil }
        panel.receive(["type": "config", "configured": true])
        panel.automatic = false
        panel.start(voice: true)
        let id = events.first!["id"] as! String
        panel.receive(["type": "ready", "id": id])
        mic.feed(1)
        panel.finishVoice()
        precondition(events.count == 1)
        mic.feed(1)
        mic.tail = Data([13, 14])
        panel.finishVoice()
        precondition(events[2]["pcm"] as? String == "DQ4=")
        for _ in 0..<2 {
            panel.receive(["type": "thinking", "id": id])
            let before = events.count
            mic.feed(7, count: 3)
            precondition(events.count == before)
            mic.feed(0)
            mic.feed(2, count: 2)
            precondition(events[before]["action"] as? String == "speech_start")
            mic.feed(255, count: 21)
            precondition(panel.phase == .thinking && mic.starts == 1)
            panel.finishVoice()
            precondition(events.last!["action"] as? String == "speech_finish")
            panel.receive([
                "type": "speech", "id": id, "accepted": true, "text": "已追加", "utterance": events.last!["utterance"]!
            ])
            precondition(panel.monitor == .armed && panel.notice == "已追加")
        }
        panel.cancel()
        precondition(mic.chunk == nil)
        for event in events { precondition(panelFrame(event) != nil) }
    }

    @MainActor static func checkNativeActivity() {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        var detectors: [TestDetector] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        panel.makeVoiceDetector = { callback in
            let detector = TestDetector()
            detector.emit = callback
            detectors.append(detector)
            return detector
        }
        panel.receive(["type": "config", "configured": true])
        panel.editDraft("查看窗口")
        panel.submit()
        let id = events[0]["id"] as! String
        panel.receive(["type": "ready", "id": id])
        panel.receive(["type": "executing", "id": id])
        panel.toggleMonitor()
        mic.feed(3, count: 7)
        precondition(events.count == 2, "Loud sound must not bypass the native detector")
        panel.toggleMonitor()
        panel.toggleMonitor()
        mic.feed(0, count: 32)
        detectors[0].speech()
        precondition(events.count == 4 && detectors[0].stopped)
        mic.feed(4, count: 8)
        detectors[1].speech()
        detectors[1].emit?(.unavailable)
        precondition(detectors[1].stopped && events[4]["action"] as? String == "speech_start")
        let audio = events.compactMap { $0["pcm"] as? String }.reduce(Data()) { $0 + Data(base64Encoded: $1)! }
        precondition(audio.count <= 96000 && audio.suffix(8 * 3200) == Data(repeating: 4, count: 8 * 3200))
        mic.feed(0, count: 12)
        panel.receive(["type": "checking", "id": id])
        mic.feed(5, count: 2)
        mic.feed(0, count: 4)
        detectors[2].emit?(.unavailable)
        precondition(panel.phase == .checking, "Fallback must not act on stale noise")
        mic.feed(6, count: 2)
        precondition(detectors[2].stopped && panel.hearingFollowup && panel.phase == .checking)
        precondition(!events.contains { $0["action"] as? String == "cancel" })
        panel.cancel()
        precondition(events.last?["action"] as? String == "cancel" && panel.phase == .stopping && mic.chunk == nil)
        panel.receive(["type": "cancelled", "id": id])
        precondition(mic.chunk == nil)
    }

    @MainActor static func checkDeadline() {
        for start in [4.9, 5.1] {
            let mic = TestMicrophone()
            var events: [[String: Any]] = []
            let panel = PanelState(microphone: mic) { events.append($0) }
            var time: TimeInterval = 0
            panel.now = { time }
            let detector = TestDetector()
            panel.makeVoiceDetector = { callback in
                detector.emit = callback
                return detector
            }
            panel.receive([
                "type": "config", "configured": true, "modelId": "m1",
                "models": [
                    ["id": "m1", "mode": "realtime", "label": "实时一"], ["id": "m2", "mode": "realtime", "label": "实时二"]
                ]
            ])
            precondition(panel.currentModel?.id == "m1" && panel.modeHint.contains("实时一"))
            panel.editDraft("看一下日历")
            panel.submit()
            let id = events[0]["id"] as! String
            panel.receive(["type": "ready", "id": id])
            panel.toggleMonitor()
            panel.receive(["type": "result", "id": id, "text": "已打开"])
            precondition(panel.reply == "已打开" && panel.remaining == 5 && panel.monitor == .armed)
            panel.switchModel("m2")
            precondition(!panel.canSwitch && events.count == 2 && panel.currentModel?.id == "m1")
            mic.capturedAt = start
            time = 5.1
            mic.feed(7)
            panel.refreshListening()
            detector.speech()
            if start < 5 {
                precondition(panel.hearingFollowup && events[2]["capturedAt"] as? Double == 4.9)
                time = 8
                panel.refreshListening()
                mic.feed(0, count: 12)
                precondition(events.last?["action"] as? String == "speech_finish")
                let phrase = events.last!["utterance"] as! String
                panel.receive(["type": "speech", "id": id, "utterance": "old", "accepted": true])
                precondition(panel.remaining == 0)
                panel.receive(["type": "speech", "id": id, "utterance": phrase, "accepted": true])
                precondition(panel.remaining == nil && panel.monitor == .armed)
                panel.receive(["type": "replanning", "id": id])
                panel.receive(["type": "result", "id": id, "text": "已更新"])
                time += 5
                panel.refreshListening()
            } else {
                precondition(!events.contains { $0["pcm"] != nil })
            }
            precondition(mic.chunk == nil && events.last?["action"] as? String == "end_listening")
            precondition(!panel.canSwitch)
            panel.receive(["type": "done", "id": id, "text": "结束"])
            precondition(panel.canSwitch)
        }
    }

    @MainActor static func checkResultDuringSpeech() {
        let mic = TestMicrophone()
        var events: [[String: Any]] = []
        let panel = PanelState(microphone: mic) { events.append($0) }
        var time: TimeInterval = 0
        panel.now = { time }
        panel.makeVoiceDetector = { _ in nil }
        panel.receive(["type": "config", "configured": true])
        panel.start(voice: true)
        let id = events[0]["id"] as! String
        precondition(events[0]["continuous"] as? Bool == true)
        panel.receive(["type": "ready", "id": id])
        mic.feed(2, count: 2)
        mic.feed(0, count: 12)
        mic.feed(3, count: 2)
        panel.receive(["type": "result", "text": "打开表单", "id": id])
        time = 6
        panel.refreshListening()
        precondition(panel.hearingFollowup && panel.reply == "打开表单")
        mic.feed(4)
        panel.finishVoice()
        precondition(events.last?["action"] as? String == "speech_finish")
        time += 5
        panel.refreshListening()
        precondition(mic.chunk == nil && panel.notice.contains("未知"), "Realtime waits forever for receipt")
        precondition(events.last?["action"] as? String == "end_listening")
        precondition(!events.contains { ["cancel", "speech_abort"].contains($0["action"] as? String ?? "") })
        panel.receive(["type": "replanning", "id": id])
        panel.receive(["type": "done", "id": id, "text": "已更新"])
        precondition(panel.reply == "已更新" && mic.chunk == nil && panel.canSwitch)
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
