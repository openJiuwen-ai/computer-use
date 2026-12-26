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
