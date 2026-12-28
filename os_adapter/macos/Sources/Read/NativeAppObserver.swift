// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Change hints belong to one process incarnation. Notifications never query
/// provider content, mutate directory lifetimes, or authorize another input.
@MainActor final class NativeAppObserver {
    /// Observe only an exact field during a pending loan. The existing app
    /// subscription must support value changes. Never arm one here.
    final class FieldWatch {
        fileprivate let element: AXUIElement
        fileprivate(set) var changedAt: TimeInterval?
        fileprivate(set) var active = true
        fileprivate init(_ element: AXUIElement) { self.element = element }
    }

    typealias ObserveField = @MainActor (NSRunningApplication, AXUIElement) -> FieldWatch?

    func observeField(_ owner: NSRunningApplication, _ element: AXUIElement) -> FieldWatch? {
        guard !closed, let record = records[owner.processIdentifier], record.owner.isEqual(owner),
            record.registration.notifications.contains("AXValueChanged"), record.field == nil
        else { return nil }
        let watch = FieldWatch(element)
        record.field = watch
        return watch
    }

    struct Stamp: Sendable, Equatable {
        let session: String
        let application: String
        let incarnation: String
        let token: String
        var wire: [String: Any] {
            ["session": session, "application": application, "incarnation": incarnation, "token": token]
        }
    }
    struct Status {
        let stamp: Stamp?
        let notifications: [String]
        var available: Bool { stamp != nil }
    }
    struct Change: Sendable {
        let stamp: Stamp?
        let reason: String
        let events: [String]
        let elapsedMs: Double
        var sourceNode: String? = nil
        var valueSourceNodes: [String] = []
        var focusSourceNode: String? = nil
    }
    struct Registration {
        let observer: AXObserver?
        let notifications: [String]
        let stop: @MainActor () -> Void
    }
    struct Services {
        var notices = NativeWindowNotice.Services()
        var process: @MainActor (pid_t) -> NativeProcessIdentity? = { NativeProcessIdentity.read($0) }
        var register: @MainActor (pid_t, UnsafeMutableRawPointer) throws -> Registration? = {
            try NativeAppObserver.register($0, context: $1)
        }
    }
    struct WindowLayoutScope: Equatable {
        let instance: String
        let surface: String
        let window: String
        let id: CGWindowID
    }
    private struct WindowLayout {
        let scope: WindowLayoutScope
        let root: AXUIElement
        var epoch: UInt64?
    }
    // The last event from a different source bounds the range of tokens
    // for which all events of this kind identify one retained element.
    private struct EventSource {
        var node: String?
        var last: UInt64 = 0
        var boundary: UInt64 = 0

        mutating func record(_ source: String?, at epoch: UInt64) {
            if source != node {
                boundary = last
                node = source
            }
            last = epoch
        }

        func since(_ after: UInt64) -> String? {
            after >= boundary && after < last ? node : nil
        }
    }
    // Keep at most a control and its document echo. Older cursors crossing
    // an unknown or evicted source cannot establish a unique value change.
    private struct ValueSources {
        var last = [String: UInt64]()
        var overflow: UInt64 = 0

        mutating func record(_ source: String?, at epoch: UInt64) {
            guard let source else { overflow = epoch; return }
            last[source] = epoch
            if last.count > 2, let oldest = last.min(by: { $0.value < $1.value }) {
                overflow = max(overflow, oldest.value)
                last.removeValue(forKey: oldest.key)
            }
        }

        func since(_ after: UInt64) -> [String] {
            guard after >= overflow else { return [] }
            return last.compactMap { $0.value > after ? $0.key : nil }.sorted()
        }
    }

    private final class Record {
        let owner: NSRunningApplication
        let process: NativeProcessIdentity
        let application: String
        let session: String
        let incarnation = UUID().uuidString
        let registration: Registration
        var epoch: UInt64 = 0
        var source = EventSource()
        var valueSource = ValueSources()
        var focusSource = EventSource()
        var last = [String: UInt64]()
        weak var field: FieldWatch?
        var notices: NativeWindowNotice?
        var windowLayouts = [WindowLayout]()
        init(owner: NSRunningApplication, process: NativeProcessIdentity, application: String, session: String,
             registration: Registration) {
            self.owner = owner; self.process = process; self.application = application
            self.session = session; self.registration = registration
        }
        func stamp() -> Stamp {
            Stamp(session: session, application: application, incarnation: incarnation, token: "\(incarnation):\(epoch)")
        }
        func events(after: UInt64) -> [String] {
            last.filter { $0.value > after }.sorted { $0.value < $1.value }.map(\.key)
        }
    }
    private struct Waiter {
        let pid: pid_t
        let incarnation: String
        let session: String
        let after: UInt64
        let started: TimeInterval
        let continuation: CheckedContinuation<Change, Error>
        var timer: Task<Void, Never>?
    }
    var resolveSource: ((AXUIElement, NSRunningApplication) -> String?)?
    private let services: Services
    private var records = [pid_t: Record]()
    private var waiters = [UUID: Waiter]()
    private var termination: NSObjectProtocol?
    private var closed = false

    init(services: Services = Services(), watchTermination: Bool = true) {
        self.services = services
        if watchTermination {
            termination = NSWorkspace.shared.notificationCenter.addObserver(
                forName: NSWorkspace.didTerminateApplicationNotification, object: nil, queue: .main
            ) { [weak self] notification in
                let owner = notification.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
                MainActor.assumeIsolated {
                    guard let owner,
                        let record = self?.records[owner.processIdentifier], record.owner.isEqual(owner),
                        record.owner.isTerminated else { return }
                    self?.retire(owner.processIdentifier)
                }
            }
        }
    }

    private static func register(_ pid: pid_t, context: UnsafeMutableRawPointer) throws -> Registration? {
        guard AXIsProcessTrusted() else { return nil }
        let metric = RequestDiagnostics.metrics?.start(.appObserverRegistration)
        defer { metric?.end() }
        var observer: AXObserver?
        let status = AXObserverCreate(pid, { observer, element, name, context in
            guard let context else { return }
            MainActor.assumeIsolated {
                Unmanaged<NativeAppObserver>.fromOpaque(context).takeUnretainedValue()
                    .notified(observer, element: element, name: name as String)
            }
        }, &observer)
        guard status == .success, let observer else { return nil }
        let root = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(root, 0.05)
        let names = [
            "AXWindowCreated", "AXSheetCreated", "AXUIElementDestroyed", "AXLayoutChanged", "AXFocusedUIElementChanged",
            "AXMainWindowChanged", "AXFocusedWindowChanged", "AXValueChanged", "AXSelectedTextChanged",
            "AXMenuOpened", "AXMenuClosed"
        ]
        var supported = [String](), statuses = [String: Int32]()
        do {
            for name in names {
                try RequestDiagnostics.checkCancellation()
                let result = AXObserverAddNotification(observer, root, name as CFString, context)
                statuses[name] = result.rawValue
                if result == .success { supported.append(name) }
            }
        } catch {
            for name in supported { _ = AXObserverRemoveNotification(observer, root, name as CFString) }
            throw error
        }
        // A provider may become available after AX opt-in/initialization. Only
        // a definite unsupported declaration can survive as an unavailable
        // lifetime record; transient registration failures may be tried later.
        if supported.isEmpty && statuses.values.contains(where: { $0 != AXError.notificationUnsupported.rawValue }) {
            return nil
        }
        CFRunLoopAddSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(observer), .commonModes)
        diagnose(["kind": "app_observer_registration", "pid": pid, "statuses": statuses])
        return Registration(observer: observer, notifications: supported, stop: {
            CFRunLoopRemoveSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(observer), .commonModes)
            for name in supported { _ = AXObserverRemoveNotification(observer, root, name as CFString) }
        })
    }

    func status(owner: NSRunningApplication, application: String, session: String,
                expected: NativeProcessIdentity?, arm: Bool = true) throws -> Status {
        guard !closed else { return Status(stamp: nil, notifications: []) }
        let pid = owner.processIdentifier
        let current = services.process(pid)
        if let prior = records[pid], let current, current != prior.process { retire(pid) }
        // Unknown kernel facts suspend event assistance without destroying the
        // retained subscription. Only a known different incarnation retires it.
        guard let process = current, process == expected else { return Status(stamp: nil, notifications: []) }
        if let prior = records[pid], prior.process != process || prior.application != application || prior.session != session {
            retire(pid)
        }
        if records[pid] == nil {
            guard arm else { return Status(stamp: nil, notifications: []) }
            guard let registration = try services.register(pid, Unmanaged.passUnretained(self).toOpaque()) else {
                return Status(stamp: nil, notifications: [])
            }
            records[pid] = Record(owner: owner, process: process, application: application, session: session,
                registration: registration)
        }
        let record = records[pid]!
        return Status(stamp: record.registration.notifications.isEmpty ? nil : record.stamp(),
                      notifications: record.registration.notifications)
    }

    /// Requested-input admission borrows only the already-armed record. This
    /// performs no registration, provider call or kernel/foreground query.
    func latest(_ armed: Stamp) -> Stamp? {
        guard !closed, let record = records.values.first(where: {
            $0.incarnation == armed.incarnation && $0.application == armed.application && $0.session == armed.session
        }), !record.registration.notifications.isEmpty else { return nil }
        let prefix = record.incarnation + ":"
        guard armed.token.hasPrefix(prefix), let epoch = UInt64(armed.token.dropFirst(prefix.count)),
            epoch <= record.epoch else { return nil }
        return record.stamp()
    }

    /// Wait for a new event following a synchronous receiver sample. Borrow
    /// only the existing registration. No event is consumed from other readers.
    func waitAfterLatestChange(_ owner: NSRunningApplication, _ armed: Stamp, _ timeoutMs: Int) async -> [String] {
        guard let current = latest(armed) else { return [] }
        let result = try? await wait(
            owner: owner, application: current.application, session: current.session,
            after: current.token, timeoutMs: timeoutMs)
        return result?.events ?? []
    }

    /// Borrow an already-armed change marker without querying or registering the provider.
    func windowScopeEpoch(owner: NSRunningApplication, session: String) -> (incarnation: String, epoch: UInt64)? {
        guard !closed, let record = records[owner.processIdentifier], record.owner.isEqual(owner),
            record.session == session else { return nil }
        let notifications = ["AXWindowCreated", "AXSheetCreated", "AXUIElementDestroyed", "AXMenuOpened", "AXMenuClosed"]
        let epoch = notifications.compactMap { record.last[$0] }.max() ?? 0
        return (record.incarnation, epoch)
    }

    private func layoutRecord(_ stamp: Stamp, process: NativeProcessIdentity) -> (Record, UInt64)? {
        guard !closed, let record = records[process.pid], record.process == process,
            record.session == stamp.session, record.application == stamp.application,
            record.incarnation == stamp.incarnation,
            record.registration.notifications.contains("AXLayoutChanged")
        else { return nil }
        let prefix = record.incarnation + ":"
        guard stamp.token.hasPrefix(prefix), let epoch = UInt64(stamp.token.dropFirst(prefix.count)),
            epoch <= record.epoch else { return nil }
        return (record, epoch)
    }

    /// Track only a write's retained exact root. Older bounded entries are hints, never lifetime authority.
    func trackWindowLayout(_ stamp: Stamp, process: NativeProcessIdentity, scope: WindowLayoutScope,
                           root: AXUIElement) {
        guard let (record, _) = layoutRecord(stamp, process: process) else { return }
        let prior = record.windowLayouts.firstIndex { $0.scope == scope }.map { record.windowLayouts.remove(at: $0) }
        let epoch = prior.flatMap { CFEqual($0.root, root) ? $0.epoch : nil }
        record.windowLayouts.append(WindowLayout(scope: scope, root: root, epoch: epoch))
        let matching = record.windowLayouts.indices.filter { CFEqual(record.windowLayouts[$0].root, root) }
        if matching.count > 1 {
            for index in matching { record.windowLayouts[index].epoch = nil }
        }
        if record.windowLayouts.count > 32 { record.windowLayouts.removeFirst() }
    }

    /// Publish only evidence for the current confirmed root and no newer than the catalogue's sampled stamp.
    func windowLayoutToken(_ stamp: Stamp, process: NativeProcessIdentity, scope: WindowLayoutScope,
                           root: AXUIElement) -> String? {
        guard let (record, sampledEpoch) = layoutRecord(stamp, process: process),
            let layout = record.windowLayouts.first(where: { $0.scope == scope && CFEqual($0.root, root) }),
            let epoch = layout.epoch, epoch <= sampledEpoch else { return nil }
        return "\(record.incarnation):\(epoch)"
    }

    /// Only an already watched application that received an actual foreground input is eligible.
    func noteForegroundInput(pid: pid_t) {
        guard let record = records[pid], record.registration.notifications.contains("AXWindowCreated") else { return }
        if record.notices == nil {
            record.notices = NativeWindowNotice(pid: pid, services: services.notices)
        }
        record.notices?.markInput()
    }

    func windowNotices(owner: NSRunningApplication, through stamp: Stamp) -> [[String: String]] {
        guard let record = records[owner.processIdentifier], record.owner.isEqual(owner),
            let notices = record.notices, record.session == stamp.session, record.application == stamp.application,
            record.incarnation == stamp.incarnation, stamp.token.hasPrefix(record.incarnation + ":"),
            let epoch = UInt64(stamp.token.dropFirst(record.incarnation.count + 1)), epoch <= record.epoch
        else { return [] }
        return notices.snapshot(through: epoch, incarnation: record.incarnation)
    }

    private func notified(_ observer: AXObserver, element: AXUIElement, name: String) {
        guard let record = records.values.first(where: {
            $0.registration.observer.map { CFEqual($0, observer) } == true
        }) else { return }
        recordEvent(pid: record.process.pid, incarnation: record.incarnation, name: name, element: element)
    }

    /// The same leaf event adapter is used by AX callbacks and mechanism probes.
    func recordEvent(pid: pid_t, incarnation: String, name: String, element: AXUIElement? = nil) {
        guard let record = records[pid], record.incarnation == incarnation,
            record.registration.notifications.contains(name) else { return }
        let source = element.flatMap { resolveSource?($0, record.owner) }
        record.epoch += 1
        record.source.record(source, at: record.epoch)
        if name == "AXValueChanged" { record.valueSource.record(source, at: record.epoch) }
        if name == "AXFocusedUIElementChanged" { record.focusSource.record(source, at: record.epoch) }
        record.last[name] = record.epoch
        if name == "AXValueChanged", let field = record.field, let element, CFEqual(field.element, element) {
            field.changedAt = ProcessInfo.processInfo.systemUptime
        }
        if name == "AXLayoutChanged", let element {
            // The callback neither queries AX nor infers a window from a descendant. Leave unmatched hints app-wide.
            let matching = record.windowLayouts.indices.filter { CFEqual(record.windowLayouts[$0].root, element) }
            if matching.count == 1 { record.windowLayouts[matching[0]].epoch = record.epoch }
        }
        for id in waiters.keys.filter({ waiters[$0]?.incarnation == incarnation }) { complete(id, reason: "event") }
        if name == "AXWindowCreated", let element {
            record.notices?.created(element, epoch: record.epoch)
        }
    }

    func wait(owner: NSRunningApplication, application: String, session: String, after token: String,
              timeoutMs: Int) async throws -> Change {
        guard let record = records[owner.processIdentifier], record.application == application,
            !record.registration.notifications.isEmpty else {
            return Change(stamp: nil, reason: "unavailable", events: [], elapsedMs: 0)
        }
        guard record.session == session else {
            throw DriverError("App change token belongs to another session", code: .staleTarget)
        }
        let prefix = record.incarnation + ":"
        guard token.hasPrefix(prefix), let after = UInt64(token.dropFirst(prefix.count)), after <= record.epoch else {
            throw DriverError("App change token belongs to another process incarnation", code: .staleTarget)
        }
        if record.epoch > after {
            return Change(stamp: record.stamp(), reason: "event", events: record.events(after: after),
                elapsedMs: 0, sourceNode: record.source.since(after),
                valueSourceNodes: record.valueSource.since(after), focusSourceNode: record.focusSource.since(after))
        }
        let metric = RequestDiagnostics.metrics?.start(.appObserverWait)
        defer { metric?.end() }
        let started = ProcessInfo.processInfo.systemUptime
        let duration = min(Double(timeoutMs) / 1000, (RequestDiagnostics.deadline ?? .infinity) - started)
        guard duration > 0 else { throw RequestDeadlineExceeded() }
        let id = UUID()
        return try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { continuation in
                guard !Task.isCancelled else { continuation.resume(throwing: CancellationError()); return }
                waiters[id] = Waiter(pid: record.process.pid, incarnation: record.incarnation, session: session,
                    after: after, started: started, continuation: continuation)
                waiters[id]?.timer = Task { @MainActor [weak self] in
                    do { try await Task.sleep(for: .seconds(duration)) } catch { return }
                    self?.complete(id, reason: "timeout")
                }
            }
        } onCancel: {
            Task { @MainActor [weak self] in self?.cancel(id) }
        }
    }

    private func complete(_ id: UUID, reason: String) {
        guard let waiter = waiters.removeValue(forKey: id) else { return }
        waiter.timer?.cancel()
        let record = records[waiter.pid].flatMap {
            $0.incarnation == waiter.incarnation && $0.session == waiter.session ? $0 : nil
        }
        waiter.continuation.resume(returning: Change(
            stamp: record?.stamp(), reason: record == nil ? "unavailable" : reason,
            events: reason == "event" ? record?.events(after: waiter.after) ?? [] : [],
            elapsedMs: max(0, (ProcessInfo.processInfo.systemUptime - waiter.started) * 1000),
            sourceNode: reason == "event" ? record?.source.since(waiter.after) : nil,
            valueSourceNodes: reason == "event" ? (record?.valueSource.since(waiter.after) ?? []) : [],
            focusSourceNode: reason == "event" ? record?.focusSource.since(waiter.after) : nil))
    }
    private func cancel(_ id: UUID) {
        guard let waiter = waiters.removeValue(forKey: id) else { return }
        waiter.timer?.cancel()
        waiter.continuation.resume(throwing: CancellationError())
    }
    private func retire(_ pid: pid_t) {
        records[pid]?.field?.active = false
        records.removeValue(forKey: pid)?.registration.stop()
        for id in waiters.keys.filter({ waiters[$0]?.pid == pid }) { complete(id, reason: "unavailable") }
    }
    func stop() {
        guard !closed else { return }
        closed = true
        if let termination { NSWorkspace.shared.notificationCenter.removeObserver(termination) }
        termination = nil
        for id in Array(waiters.keys) { cancel(id) }
        for pid in Array(records.keys) { retire(pid) }
    }
}
