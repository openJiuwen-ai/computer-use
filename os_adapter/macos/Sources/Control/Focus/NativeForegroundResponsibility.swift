// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// One operation owns its original foreground across every selected candidate.
/// Restoration phases borrow this one owner; it never qualifies AX input.
@MainActor final class NativeForegroundResponsibility {
    @TaskLocal static var current: NativeForegroundResponsibility?

    struct Snapshot {
        var foregroundPID: pid_t?
        var activity: [UInt32]
    }
    enum ActivityState { case settled, ownInputPending, userActivity }

    private(set) var original: NativeProcessIdentity?
    private(set) var originalWindow: NativeForegroundWindow?
    private(set) var initialActivity = [UInt32]()
    private var ownInput = [UInt32]()
    var expectedActivity: [UInt32] { zip(initialActivity, ownInput).map { $0 &+ $1 } }
    var hasForegroundObligation: Bool { touched && foregroundObligation }
    private let snapshot: @MainActor () -> Snapshot
    private let process: @MainActor (pid_t) -> NativeProcessIdentity?
    private var check: @MainActor () throws -> Void
    private let window: @MainActor (pid_t) -> NativeForegroundWindow?
    private let watchActivation: Bool
    private var activationObserver: NSObjectProtocol?
    /// Armed only while the writer still owns its post-click observation.
    var onTargetActivation: (@MainActor () -> Void)?
    private var targets = Set<NativeProcessIdentity>()
    private var target: NativeProcessIdentity?
    private var touched = false
    private var foregroundObligation = false
    private var sawTargetFront = false
    // An activation and a subsequent takeover can both happen during one
    // helper call. Only observations newer than that attempt count.
    private var originalForegroundObservations: UInt = 0
    private(set) var localFocusPost: (process: NativeProcessIdentity, settleUntil: TimeInterval)?
    private(set) var unconfirmedActivityReturn: NativeProcessIdentity?
    private var inputStarted = false
    var commandOrder: NativeCommandWindowOrder?
    private var ownershipLost = false
    private var restored = false
    private var lastRestoration: NativeForegroundRestorationScope.Outcome?
    private(set) var retainedPresentation: (@MainActor () throws -> NativeForegroundResult.Presentation)?
    private var expectedWindow: NativeForegroundWindow?

    init(
        snapshot: @escaping @MainActor () -> Snapshot = NativeForegroundResponsibility.desktopSnapshot,
        process: @escaping @MainActor (pid_t) -> NativeProcessIdentity? = NativeProcessIdentity.read,
        window: @escaping @MainActor (pid_t) -> NativeForegroundWindow? = NativeForegroundWindow.focused,
        check: @escaping @MainActor () throws -> Void = RequestDiagnostics.checkCancellation,
        watchActivation: Bool = true
    ) {
        self.snapshot = snapshot
        self.process = process
        self.window = window
        self.check = check
        self.watchActivation = watchActivation
    }

    private func claim() {
        stop()
        targets.removeAll()
        ownershipLost = false
        sawTargetFront = false
        let initial = snapshot()
        original = initial.foregroundPID.flatMap(process)
        originalWindow = initial.foregroundPID.flatMap(window)
        initialActivity = initial.activity
        ownInput = Array(repeating: 0, count: initial.activity.count)
        if watchActivation {
            activationObserver = NSWorkspace.shared.notificationCenter.addObserver(
                forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
            ) { [weak self] notification in
                let app = notification.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
                MainActor.assumeIsolated {
                    guard let self, let app, let identity = self.process(app.processIdentifier) else { return }
                    self.recordActivation(identity)
                }
            }
        }
    }

    static func desktopSnapshot() -> Snapshot {
        .init(foregroundPID: NSWorkspace.shared.frontmostApplication?.processIdentifier, activity:
            [CGEventType.leftMouseDown, .rightMouseDown, .otherMouseDown, .keyDown, .flagsChanged, .scrollWheel].map {
                CGEventSource.counterForEventType(.hidSystemState, eventType: $0)
            })
    }
    static let activityTypes: [CGEventType] = [.leftMouseDown, .rightMouseDown, .otherMouseDown, .keyDown, .flagsChanged, .scrollWheel]

    func activityState(_ values: [UInt32]) -> ActivityState {
        guard values.count == initialActivity.count, ownInput.count == initialActivity.count else { return .ownInputPending }
        var pending = false
        for index in values.indices {
            let delta = values[index] &- initialActivity[index]
            if delta > ownInput[index] { return .userActivity }
            if delta < ownInput[index] { pending = true }
        }
        return pending ? .ownInputPending : .settled
    }

    /// Count only our actual unconditional global post. A queued own event
    /// not reflected in HID counters is pending, never invented user activity.
    func willPostGlobalInput(_ type: CGEventType) {
        guard touched else { return }
        let current = snapshot()
        observeForeground(current.foregroundPID)
        if foregroundObligation, activityState(current.activity) == .userActivity { ownershipLost = true }
        if let index = Self.activityTypes.firstIndex(of: type), ownInput.indices.contains(index) { ownInput[index] &+= 1 }
    }

    func recordPotentialForegroundEffect(target: NativeProcessIdentity?, foreground: Bool = false) {
        // The user may keep working between admission and our first effect.
        // Only the live context at this first claim can become our original.
        if !touched || foreground && !foregroundObligation { claim() }
        touched = true
        self.target = target
        if let target { targets.insert(target) }
        if foreground {
            foregroundObligation = true
            restored = false
        }
    }

    func recordActivation(_ identity: NativeProcessIdentity) {
        commandOrder?.observeActivation(identity.pid)
        guard touched, let original else { return }
        if identity == original {
            originalForegroundObservations &+= 1
            unconfirmedActivityReturn = nil
            return
        }
        if targets.contains(identity) {
            observeForeground(identity.pid)
            if identity == target, !ownershipLost { onTargetActivation?() }
        } else { ownershipLost = true }
    }

    func recordLocalFocusPost(to process: NativeProcessIdentity?) {
        guard let process, let original, original != process else { return }
        // A subsequent title press must not shorten an observed cold
        // transition or add a second full delay to that preparation.
        let previous = localFocusPost?.process == process ? localFocusPost?.settleUntil : nil
        localFocusPost = (process, max(previous ?? 0, ProcessInfo.processInfo.systemUptime + 0.06))
    }

    /// Anchor one shared interval to the actual cold transition. A recipient
    /// can defer ordering a window until its next presentation completes.
    func observedLocalActivation(of process: NativeProcessIdentity) {
        guard localFocusPost?.process == process else { return }
        localFocusPost?.settleUntil = ProcessInfo.processInfo.systemUptime + 0.25
    }

    /// A pending handback is a fact about the user's app, not the
    /// addressed receiver. Keep the next phase from issuing it again.
    func recordUnconfirmedActivityReturn(from process: NativeProcessIdentity) {
        unconfirmedActivityReturn = process
        if localFocusPost?.process == process { localFocusPost = nil }
    }

    /// Borrow an already acquired native-call observation. This only records
    /// an actual excursion; it performs no query, restoration or input gate.
    func observeForeground(_ pid: pid_t?) {
        guard touched, let pid, let original, pid != original.pid else { return }
        if targets.contains(where: { $0.pid == pid }) {
            sawTargetFront = true
            foregroundObligation = true
            restored = false
        } else {
            // The user may switch away before the business down activates
            // our presenter. That later excursion cannot reclaim their desktop.
            ownershipLost = true
        }
    }

    /// Poll only the desktop facts while a cold post is settling. Window and
    /// process identity are checked again by the actual restoration owner.
    func foregroundAfterLocalPost() -> pid_t? {
        let current = snapshot()
        observeForeground(current.foregroundPID)
        guard !ownershipLost, activityState(current.activity) == .settled else { return nil }
        return current.foregroundPID
    }

    func state(target: NativeProcessIdentity?) -> NativeForegroundRestorationScope.State {
        let current = snapshot()
        observeForeground(current.foregroundPID)
        let focusedWindow = originalWindow != nil && current.foregroundPID == original?.pid
            ? current.foregroundPID.flatMap(window) : nil
        let originalWindowCurrent = originalWindow.map { originalWindow in
            originalWindow.matches(focusedWindow)
        } ?? true
        if touched, current.foregroundPID == original?.pid, !originalWindowCurrent,
            targets.contains(where: { $0.pid == current.foregroundPID }) {
            foregroundObligation = true
            restored = false
        }
        if foregroundObligation, activityState(current.activity) == .userActivity { ownershipLost = true }
        if foregroundObligation, let pid = current.foregroundPID, pid != original?.pid,
            !targets.contains(where: { $0.pid == pid }) { ownershipLost = true }
        let originalCurrent = original.map { process($0.pid) == $0 } ?? false
        if originalCurrent, current.foregroundPID == original?.pid {
            originalForegroundObservations &+= 1
            unconfirmedActivityReturn = nil
        }
        return .init(
            foregroundPID: current.foregroundPID,
            originalCurrent: originalCurrent,
            targetCurrent: target.map { process($0.pid) == $0 } ?? false,
            activity: current.activity, externalActivation: foregroundObligation && ownershipLost,
            originalWindowCurrent: originalWindowCurrent, focusedWindow: focusedWindow,
            originalForegroundObservations: originalForegroundObservations)
    }

    /// The requested-input barrier remains purely local, with no desktop or
    /// provider query and no change to dispatch/confirmation authority.
    func recordRequestedInput() { inputStarted = true }

    func finishCommandWindowOrder(keepForKey: Bool, deadline: TimeInterval, receipt: NativeExecutionReceipt) async {
        guard let commandOrder else { return }
        let outcome: NativeForegroundRestorationScope.Outcome
        if keepForKey {
            guard commandOrder.observeBeforeInput() else { return }
            outcome = .retained
        } else {
            self.commandOrder = nil
            if !inputStarted { commandOrder.observeBeforeInput() }
            if receipt.cleanup == "complete" {
                outcome = await commandOrder.finish(deadline: deadline, check: checkRestoration) {
                    receipt.recordPreparation("return focused user window above the background command document")
                }
            } else { outcome = .unknown }
        }
        diagnose(["kind": "command_window_order", "phase": keepForKey ? "preparation" : "cleanup",
                  "window": commandOrder.window, "userPID": commandOrder.user, "outcome": outcome.rawValue])
        // The window order has its own outcome. Settling it releases no input resources.
        NativeInputActivity.current?.recordForegroundRestoration(outcome.rawValue,
            originalPID: commandOrder.user, targetPID: commandOrder.owner, windowOrderOnly: true)
    }

    func recordRestoration(_ outcome: NativeForegroundRestorationScope.Outcome) {
        lastRestoration = outcome
        if outcome == .restored {
            restored = true
            foregroundObligation = true
            localFocusPost = nil
            retainedPresentation = nil
        }
        if outcome == .ownershipLost, foregroundObligation { ownershipLost = true }
    }

    /// Restoration concerns process ownership and the original operation
    /// deadline. An ended target Element/Window is not its receiving object.
    func checkRestoration() throws { try check() }

    /// Preserve activity through our own return. This never causes an
    /// activation request and grants no authority over a later user switch.
    func activityForReturn(
        for process: NativeProcessIdentity, input: NativeForegroundRestorationScope.InputState
    ) -> NativeActivityHandback? {
        guard !restored, !ownershipLost, sawTargetFront, hasForegroundObligation,
              let original, original != process, target == process, retainedPresentation == nil,
              input == .completed || input == .notDispatched && !inputStarted && localFocusPost?.process == process
        else { return nil }
        return NativeActivityHandback(borrower: process, activity: expectedActivity)
    }

    func retainPresentation(_ probe: @escaping @MainActor () throws -> NativeForegroundResult.Presentation) {
        retainedPresentation = probe
    }

    func sampleRetainedPresentation() throws -> NativeForegroundResult.Presentation? {
        guard let probe = retainedPresentation else { return nil }
        let result = try probe()
        if result == .absent { retainedPresentation = nil }
        return result
    }

    /// Suspend only a proven presented interaction. No work is scheduled
    /// between public calls; the passive observer only relinquishes ownership.
    func suspend() -> Bool {
        guard retainedPresentation != nil, hasForegroundObligation, !restored, !ownershipLost else { return false }
        expectedWindow = snapshot().foregroundPID.flatMap(window)
        return true
    }

    func resume(check: @escaping @MainActor () throws -> Void) -> Bool {
        self.check = check
        let current = state(target: target)
        if let expectedWindow, !expectedWindow.matches(current.foregroundPID.flatMap(window)) { ownershipLost = true }
        guard !ownershipLost else { return false }
        _ = try? sampleRetainedPresentation()
        inputStarted = false
        localFocusPost = nil
        return true
    }

    func report(to activity: NativeInputActivity) {
        guard touched else { return }
        let current = state(target: target)
        if sawTargetFront { activity.recordOwnedForegroundExcursion() }
        let outcome: String
        if current.externalActivation { outcome = "ownershipLost" }
        else if !current.originalCurrent { outcome = "unknown" }
        else if current.foregroundPID == original?.pid && current.originalWindowCurrent {
            outcome = restored ? "restored" : "notNeeded"
        }
        else if inputStarted && activityState(current.activity) == .ownInputPending { outcome = "unknown" }
        else if let value = lastRestoration, [.failed, .unknown, .unavailable].contains(value) { outcome = value.rawValue }
        else if current.foregroundPID == target?.pid, current.targetCurrent { outcome = "retained" }
        else { outcome = "unknown" }
        activity.recordForegroundRestoration(outcome, originalPID: original?.pid, targetPID: target?.pid)
    }

    func stop() {
        onTargetActivation = nil
        if let activationObserver { NSWorkspace.shared.notificationCenter.removeObserver(activationObserver) }
        activationObserver = nil
    }
}
