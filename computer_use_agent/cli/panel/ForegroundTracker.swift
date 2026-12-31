// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

enum DictationEvent {
    case ready
    case activity(TimeInterval?, audible: Bool, confirmed: Bool)
    case pause(Int, endSample: Int)
    case finishing
    case drained(limitReached: Bool)
    case transcript(String, final: Bool, endSample: Int? = nil, resetHypothesis: Bool = false)
    case turnEnd(String, endSample: Int)
    case progress(endSample: Int, resetHypothesis: Bool)
    case skipped(String, selectionFailed: Bool = false)
    case failure(String, draft: String? = nil, limitReached: Bool = false)
}

@MainActor protocol PanelMicrophone {
    var capturedAt: TimeInterval? { get }
    var inputKey: String { get }
    func start(
        onChunk: @escaping (Data, Float) -> Void, onError: @escaping (String) -> Void, onReady: @escaping () -> Void)
    func flushAvailable()
    func stop()
}

extension PanelMicrophone {
    var capturedAt: TimeInterval? { nil }
    var inputKey: String { "" }
}
extension Microphone: PanelMicrophone {}

/// Base64 may consist entirely of slashes. Avoid doubling a buffered audio frame on the wire.
func panelFrame(_ event: [String: Any]) -> Data? {
    guard let data = try? JSONSerialization.data(withJSONObject: event, options: .withoutEscapingSlashes),
        data.count < 65536
    else { return nil }
    return data
}

/// The panel and SDK have independent window references. Only a native identity crosses that boundary.
@MainActor final class ForegroundTracker {
    struct Owner: Equatable {
        let pid: Int32
        let name: String
        let launch: Date?
    }

    struct Window {
        let number: UInt32
        let title: String
    }

    enum Failure: String, Error {
        case noApp = "no_foreground_window"
        case panel = "panel_foreground"
        case unavailable = "window_list_unavailable"
        case hidden = "no_visible_windows"
        case replaced = "window_replaced"
        case changed = "foreground_changed"
    }

    typealias Selection = Result<(Owner, Window), Failure>
    typealias Completion = (Selection) -> Void
    typealias Lookup = (Int32, @escaping ([Window]?) -> Void) -> Void
    private let panel: Int32
    private let front: () -> Owner?
    private let lookup: Lookup
    private let running: (Owner) -> Bool
    private var recent: (owner: Owner, number: UInt32)?
    private var revision = 0
    var schedule: (Int, @escaping () -> Void) -> Void = { delay, work in
        DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(delay)) { work() }
    }

    init(panel: Int32, front: @escaping () -> Owner?, running: @escaping (Owner) -> Bool, lookup: @escaping Lookup) {
        self.panel = panel
        self.front = front
        self.running = running
        self.lookup = lookup
    }

    /// Remember only an external app that was still foreground when its metadata was read.
    func remember() {
        guard let owner = front(), owner.pid != panel else { return }
        revision += 1
        let snapshot = revision
        if recent?.owner != owner { recent = nil }
        lookup(owner.pid) { [weak self] rows in
            guard let self, snapshot == self.revision, self.front() == owner, let rows else { return }
            self.recent = rows.first.map { (owner, $0.number) }
        }
    }

    func resolve(_ complete: @escaping Completion) {
        let initial = front()
        let fromCache = initial == nil || initial?.pid == panel
        guard let owner = fromCache ? recent?.owner : initial else {
            return complete(.failure(initial == nil ? .noApp : .panel))
        }
        let cached = recent?.owner == owner ? recent?.number : nil
        let snapshot = revision
        var finished = false
        func finish(_ result: Selection) {
            guard !finished else { return }
            finished = true
            complete(result)
        }
        func unchanged() -> Bool {
            guard snapshot == revision, let current = front() else { return false }
            if let initial { return current == initial }
            return current == owner || current.pid == panel
        }
        func attempt(retry: Bool) {
            guard !finished else { return }
            guard unchanged() else {
                if front() != nil { return finish(.failure(.changed)) }
                if !retry { return finish(.failure(.noApp)) }
                return schedule(60) { attempt(retry: false) }
            }
            lookup(owner.pid) { [weak self] rows in
                guard let self, !finished else { return }
                guard unchanged() else { return finish(.failure(.changed)) }
                guard self.running(owner) else { return finish(.failure(.replaced)) }
                // A retry may recover the original window but never choose a new one.
                let exact = fromCache || !retry
                let selected = exact ? rows?.first(where: { $0.number == cached }) : rows?.first
                if let selected {
                    self.recent = (owner, selected.number)
                    return finish(.success((owner, selected)))
                }
                if retry && cached != nil { return self.schedule(60) { attempt(retry: false) } }
                if let rows { finish(.failure(rows.isEmpty ? .hidden : .replaced)) }
                else { finish(.failure(.unavailable)) }
            }
        }
        attempt(retry: true)
        if !finished { schedule(300) { finish(.failure(.unavailable)) } }
    }
}
