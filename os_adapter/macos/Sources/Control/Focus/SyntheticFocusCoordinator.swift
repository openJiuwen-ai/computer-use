// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Owns process/window preparation receipts and posted local activation leases,
/// independently of keyboard receivers. Neither proves application consumption.
/// A posted activation is not a reversible resource: its opposite event can
/// dismiss the menu/editor produced by a completed request.
@MainActor final class SyntheticFocusCoordinator {
    static let shared = SyntheticFocusCoordinator()

    struct Receipt: Equatable {
        let process: NativeProcessIdentity
        let window: CGWindowID
        let keyWindowPreparation: Bool
        var awaitingTitleActivation = false
    }
    private var prepared: [pid_t: Receipt] = [:]
    private struct ProcessObserver {
        let observer: AXObserver
        let process: NativeProcessIdentity
        var activation = NativeLocalActivationObservation.idle
        var activationEpoch: UUID?
    }
    private var observers: [pid_t: ProcessObserver] = [:]
    private let workspaceNotifications: NotificationCenter
    private let currentSession: () -> [String: Any]?
    private let foregroundPID: () -> pid_t?
    private let joinUse: (NativeProcessIdentity, Bool) -> NativeSharedApplicationUse?
    private var activationObserver: NSObjectProtocol?
    private var interruptionObservers: [NSObjectProtocol] = []
    private var interruptions: Set<Notification.Name> = []
    private var workspaceEpoch: UInt64 = 0
    private var owners = NativeApplicationUseOwners()
    private var sharedUses: [NativeProcessIdentity: NativeSharedApplicationUse] = [:]
    private var localActivations = NativeLocalActivationLeases()

    init(workspaceNotifications: NotificationCenter = NSWorkspace.shared.notificationCenter,
         foregroundPID: @escaping () -> pid_t? = { NSWorkspace.shared.frontmostApplication?.processIdentifier },
         currentSession: @escaping () -> [String: Any]? = { CGSessionCopyCurrentDictionary() as? [String: Any] },
         joinUse: @escaping (NativeProcessIdentity, Bool) -> NativeSharedApplicationUse? = {
             NativeSharedApplicationUse.join($0, existingOnly: $1)
         }) {
        self.workspaceNotifications = workspaceNotifications
        self.currentSession = currentSession
        self.foregroundPID = foregroundPID
        self.joinUse = joinUse
    }

    func admissionEpoch(_ scope: String, for intent: NativeIntent? = nil) throws -> UInt64? {
        try owners.checkAdmission(scope)
        // Launch can reuse a running instance or ask NSWorkspace to open one without activation.
        if intent?.kind == "launch" { return nil }
        observeWorkspaceInterruptions()
        guard interruptions.isEmpty else {
            throw DriverError("the desktop session is inactive or asleep", code: .desktopUnavailable)
        }
        return workspaceEpoch
    }

    @discardableResult func begin(_ use: NativeApplicationUse, since epoch: UInt64? = nil,
                                  for intent: NativeIntent? = nil) throws -> UInt64? {
        let current = try admissionEpoch(use.scope, for: intent)
        if let epoch, epoch != current {
            throw DriverError("the desktop session changed before the operation was admitted", code: .desktopUnavailable)
        }
        owners.begin(use)
        return current
    }

    func checkWrite(_ use: NativeApplicationUse, inputStarted: Bool = false) throws {
        guard owners.isCurrent(use) else {
            throw DriverError("the desktop session was interrupted during this operation", code: .desktopUnavailable,
                              effect: inputStarted ? .possible : FailureEffect.none)
        }
    }

    // A late result still belongs in the operation's receipt. It cannot
    // establish reusable preparation across a gap in desktop observation.
    private var canRememberPreparation: Bool {
        interruptions.isEmpty && (NativeApplicationUse.current.map(owners.isCurrent) ?? true)
    }

    func retainUse(_ process: NativeProcessIdentity, existingOnly: Bool = false) {
        guard let use = NativeApplicationUse.current, canRememberPreparation else { return }
        if sharedUses[process] == nil {
            let shared = joinUse(process, existingOnly)
            guard shared != nil || !existingOnly || owners.isHeld(process) else { return }
            sharedUses[process] = shared
            if shared != nil { observe(process.pid) }
        }
        owners.use(process, by: use)
    }

    func observationEpoch(_ process: NativeProcessIdentity) -> UUID? {
        guard observers[process.pid]?.process == process else { return nil }
        return sharedUses[process]?.cleanupEpoch
    }

    /// Unlike a cleanup claim, a submission receipt need not assert that the
    /// provider can report active state. It is only a record of our own post.
    func submissionEpoch(_ process: NativeProcessIdentity) -> UUID? {
        sharedUses[process]?.submissionEpoch
    }

    func startActivity(_ process: NativeProcessIdentity, window: CGWindowID, inactiveEpoch: UUID?) {
        guard canRememberPreparation, let inactiveEpoch, let shared = sharedUses[process], shared.allowsCleanup(for: inactiveEpoch),
              observers[process.pid]?.process == process,
              let front = observeForeground(for: process), front != process.pid else { return }
        shared.update(.init(epoch: inactiveEpoch, window: window))
    }

    func observedActivity(_ process: NativeProcessIdentity, window: CGWindowID) {
        guard canRememberPreparation, let shared = sharedUses[process], var record = shared.evidence, record.window == window,
              !record.observed, observers[process.pid]?.process == process,
              let front = observeForeground(for: process), front != process.pid else { return }
        record.observed = true
        shared.update(record)
    }

    func watchesOwnedRow(_ process: NativeProcessIdentity) -> Bool {
        guard let shared = sharedUses[process], let record = shared.evidence else { return false }
        return record.observed && shared.allowsCleanup(for: record.epoch)
    }

    func willAct(_ process: NativeProcessIdentity, intent: String) {
        retainUse(process, existingOnly: true)
        guard let shared = sharedUses[process], var record = shared.evidence else { return }
        guard observeForeground(for: process) != process.pid else { return }
        let preserve = record.preserve || ["openMenu", "insert", "replace", "paste"].contains(intent)
        if record.row != nil || preserve != record.preserve {
            record.row = nil
            record.rowWitness = nil
            record.preserve = preserve
            shared.update(record)
        }
    }

    func settled(_ selection: NativeRowActivityCleanup.Selection) {
        guard canRememberPreparation, let shared = sharedUses[selection.process], var record = shared.evidence,
              record.observed, !record.preserve, record.window == selection.point.window,
              let current = NativeRowActivityCleanup.selected(selection.row, until:
                min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.1)) else { return }
        shared.retainedRow = selection.row
        record.row = selection.point
        record.rowWitness = .init(holderID: shared.holderID, address: current.address)
        shared.update(record)
    }

    private func observeForeground(for process: NativeProcessIdentity) -> pid_t? {
        let front = foregroundPID()
        // A direct sample can see the user take over before the workspace
        // notification arrives. A later switch away cannot restore the old right.
        if front == process.pid { invalidateActivity(process) }
        return front
    }

    private func invalidateActivity(_ process: NativeProcessIdentity) {
        if observers[process.pid]?.process == process { observers[process.pid]?.activation = .idle }
        sharedUses[process]?.invalidateObservation()
    }

    func finish(_ use: NativeApplicationUse) {
        // NativeOperation closes while its desktop write lease is still held.
        let deadline = cleanupDeadline
        for process in owners.finish(use) {
            _ = releasePreparation(process, coordinatesDesktop: true, until: deadline)
        }
    }

    private var cleanupDeadline: TimeInterval {
        min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.25)
    }

    private func cleanupLease(ifNeeded needed: Bool, until deadline: TimeInterval) async -> DesktopLease? {
        guard needed else { return nil }
        // An operation in this driver may be waiting for its next command.
        if owners.hasOpenWrites { return DesktopLease.tryAcquireForObservation() }
        return await DesktopLease.acquireForCleanup(until: deadline)
    }

    /// A closed SDK handle can relinquish an application to another closed
    /// handle in the same live host turn. This path cannot post an event.
    func compact(_ scope: String, coveredBy groups: [UUID: (holder: UUID, pid: pid_t)]) -> [String: Any] {
        var peers = 0
        if !groups.isEmpty, let held = owners.held(by: scope), let desktop = DesktopLease.tryAcquireForObservation() {
            defer { desktop.release() }
            for process in held {
                guard let member = sharedUses[process], let receiver = groups[member.generation] else { continue }
                if owners.sharedLocally(process) {
                    guard member.hasReceiver(receiver.holder, pid: receiver.pid, for: scope) else { continue }
                } else {
                    // A handle can close out of write order. Keep the driver
                    // that alone retains the most recent actual AX row.
                    guard member.evidence?.rowWitness?.holderID != member.holderID else { continue }
                    guard member.retireOnlyTo(receiver.holder, pid: receiver.pid, for: scope) else { continue }
                    sharedUses.removeValue(forKey: process)
                    forgetPreparation(process)
                    peers += 1
                }
                member.withdraw(scope)
                owners.remove(process, from: scope)
            }
        }
        let held = owners.held(by: scope)
        let remaining = held?.compactMap { sharedUses[$0]?.advertise(scope) } ?? []
        return ["groups": remaining.sorted(), "complete": held?.isEmpty == true, "heldByOtherDrivers": peers]
    }

    func end(_ scope: String) async -> [String: Any] {
        for member in sharedUses.values { member.withdraw(scope) }
        let result = owners.end(scope)
        let retiring = result.released.map { ($0, sharedUses[$0]) }
        let deadline = cleanupDeadline
        let desktop = await cleanupLease(ifNeeded: !retiring.isEmpty, until: deadline)
        defer { desktop?.release() }
        var peers = 0, posted = 0, reasons: [String] = []
        for (process, original) in retiring {
            guard !owners.isHeld(process), sharedUses[process] === original else {
                if !reasons.contains("ownershipChanged") { reasons.append("ownershipChanged") }
                continue
            }
            let outcome = releasePreparation(process, coordinatesDesktop: desktop != nil, until: deadline)
            if outcome.retirement == .peer { peers += 1 }
            if outcome.reason == "posted" { posted += 1 }
            else if !reasons.contains(outcome.reason) { reasons.append(outcome.reason) }
        }
        return ["releasedApplications": result.released.count, "pending": result.pending,
                "heldByOtherDrivers": peers, "deactivationsPosted": posted, "cleanupSkipped": reasons]
    }

    private func releasePreparation(
        _ process: NativeProcessIdentity, coordinatesDesktop: Bool, until deadline: TimeInterval
    ) -> (retirement: NativeSharedApplicationUse.Retirement, reason: String) {
        let shared = sharedUses.removeValue(forKey: process)
        var reason = coordinatesDesktop ? "ownershipUnconfirmed" : "desktopInUse"
        let retirement: NativeSharedApplicationUse.Retirement
        if coordinatesDesktop, let shared {
            retirement = shared.retire {
                guard let record = shared.evidence, record.observed else { return }
                guard !record.preserve, let point = record.row else { reason = "preserveEffect"; return }
                guard let witness = record.rowWitness else { reason = "originalRowUnconfirmed"; return }
                guard observers[process.pid]?.process == process, shared.allowsCleanup(for: record.epoch)
                else { reason = "cleanupRightLost"; return }
                guard (try? RequestDiagnostics.checkCancellation()) != nil else { reason = "cleanupInterrupted"; return }
                guard ProcessInfo.processInfo.systemUptime < deadline else { reason = "cleanupBudgetExhausted"; return }
                if let missing = NativeRowActivityCleanup.ineligibility(process, point: point, witness: witness, holder: shared, until: deadline) {
                    reason = missing
                    return
                }
                guard let event = SyntheticFocusEvents.applicationDeactivation(),
                      shared.allowsCleanup(for: record.epoch),
                      NativeProcessIdentity.read(process.pid) == process,
                      let front = NSWorkspace.shared.frontmostApplication, front.processIdentifier != process.pid else { return }
                guard (try? RequestDiagnostics.checkCancellation()) != nil else { reason = "cleanupInterrupted"; return }
                guard ProcessInfo.processInfo.systemUptime < deadline else { reason = "cleanupBudgetExhausted"; return }
                event.postToPid(process.pid)
                reason = "posted"
                diagnoseLease(process, trigger: "lastUseEnded", outcome: "posted", reason: "settledRow",
                              effect: "unconfirmed")
            }
        } else { retirement = .unknown }
        forgetPreparation(process)
        return (retirement, retirement == .peer ? "anotherDriver" : reason)
    }

    private func forgetPreparation(_ process: NativeProcessIdentity) {
        if let record = observers[process.pid], record.process == process {
            CFRunLoopRemoveSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(record.observer), .commonModes)
            observers.removeValue(forKey: process.pid)
        }
        if prepared[process.pid]?.process == process { prepared.removeValue(forKey: process.pid) }
        if let posted = localActivations.take(process.pid, matching: process) {
            diagnoseLease(posted, trigger: "lastUseEnded", outcome: "dropped", reason: "trackingEnded")
        }
    }

    func currentActivationPost(_ target: BackgroundTarget) -> NativeActivationPost? {
        let pid = target.application.processIdentifier
        guard let process = target.capturedProcessIdentity, process.pid == pid else { return nil }
        let current = NativeProcessIdentity.read(pid)
        let foreground = observeForeground(for: process)
        if foreground == pid || current.map({ $0 != process }) == true {
            if let retained = localActivations.take(pid, matching: process) {
                diagnoseLease(retained, trigger: "currentQuery", outcome: "dropped",
                              reason: foreground == pid ? "foreground" : "processChanged")
            }
            return nil
        }
        guard current == process, foreground != nil else { return nil }
        if let shared = sharedUses[process] {
            // A peer can invalidate the shared receipt even while this
            // driver's own AX or Workspace notification is still queued.
            return shared.currentActivationPost
        }
        return localActivations.currentPost(process)
    }

    /// Called only after the unit actually posts subtype 1. Keep the identity
    /// validated before that post; a later lookup cannot adopt a replacement.
    func recordLocalActivationPosted(_ target: BackgroundTarget, process: NativeProcessIdentity,
                                     form: NativeActivationPost, during epoch: UUID?) {
        guard canRememberPreparation else {
            diagnoseLease(process, trigger: "recordPosted", outcome: "dropped", reason: "observationInterrupted")
            return
        }
        guard target.application.processIdentifier == process.pid, target.capturedProcessIdentity == process else {
            diagnoseLease(process, trigger: "recordPosted", outcome: "dropped", reason: "targetIdentityMismatch")
            return
        }
        observe(process.pid)
        let current = NativeProcessIdentity.read(process.pid)
        let foreground = observeForeground(for: process)
        if foreground == process.pid || current.map({ $0 != process }) == true {
            _ = localActivations.take(process.pid, matching: process)
            diagnoseLease(process, trigger: "recordPosted", outcome: "dropped",
                          reason: foreground == process.pid ? "foreground" : "processChanged")
            return
        }
        if let shared = sharedUses[process] {
            guard let epoch, shared.recordActivationPost(form, during: epoch) else {
                diagnoseLease(process, trigger: "recordPosted", outcome: "dropped", reason: "sharedReceiptUnavailable",
                              effect: "unconfirmed")
                return
            }
        }
        if let previous = localActivations.recordPosted(process, form: form), previous != process {
            diagnoseLease(previous, trigger: "recordPosted", outcome: "dropped", reason: "processChanged")
        }
        if observers[process.pid]?.process == process {
            observers[process.pid]?.activationEpoch = epoch
            observers[process.pid]?.activation = .awaitingNotification
        }
        diagnoseLease(process, trigger: "recordPosted", outcome: "retained", reason: "activationPosted",
                      effect: "unconfirmed")
    }

    /// Independent writes only. Never derives a key window, receiver or
    /// permission to undo focus from a process activation notification.
    func localActivity(_ reported: Bool?, for target: BackgroundTarget, afterPost: Bool) -> Bool? {
        guard let process = target.capturedProcessIdentity, canRememberPreparation,
              let registered = observers[process.pid], registered.process == process,
              registered.activation != .idle else { return reported }
        // A peer can observe deactivation and submit again before this
        // driver's notification arrives. That later post is not our witness.
        let hasPost = reported != false || registered.activation == .awaitingNotification
            || (registered.activationEpoch == submissionEpoch(process) && currentActivationPost(target) != nil)
        return observers[process.pid]?.activation.activity(reported, afterPost: afterPost, hasPost: hasPost) ?? reported
    }

    func isCurrent(_ target: BackgroundTarget, window: WindowGeometry.WindowMapping, needsKeyWindow: Bool = false)
        -> Bool
    {
        guard let process = target.capturedProcessIdentity, process.pid == window.pid else { return false }
        return hasPreparedWindow(process, window: window.id, needsKeyWindow: needsKeyWindow)
    }

    func hasPreparedWindow(_ process: NativeProcessIdentity, window: CGWindowID, needsKeyWindow: Bool) -> Bool {
        guard let receipt = prepared[process.pid], receipt.process == process, receipt.window == window,
              !needsKeyWindow || receipt.keyWindowPreparation else { return false }
        return NativeProcessIdentity.read(process.pid) == process
    }

    func remember(_ target: BackgroundTarget, window: WindowGeometry.WindowMapping, needsKeyWindow: Bool) throws {
        guard canRememberPreparation, let process = target.capturedProcessIdentity else { return }
        guard process.pid == window.pid, NativeProcessIdentity.read(window.pid) == process else {
            throw DriverError("prepared window no longer belongs to the original focus recipient", code: .staleTarget)
        }
        let prior = prepared[window.pid]
        let alreadyKey = prior?.process == process && prior?.window == window.id && prior?.keyWindowPreparation == true
        prepared[window.pid] = Receipt(
            process: process, window: window.id, keyWindowPreparation: needsKeyWindow || alreadyKey)
    }

    /// A window-addressed activation can report active before it establishes
    /// a key window. Keep this distinction across cancellation and later calls.
    func awaitTitleActivation(process: NativeProcessIdentity, window: CGWindowID) {
        guard canRememberPreparation, NativeProcessIdentity.read(process.pid) == process else { return }
        prepared[process.pid] = Receipt(
            process: process, window: window, keyWindowPreparation: false, awaitingTitleActivation: true)
    }

    func isAwaitingTitleActivation(_ target: BackgroundTarget, window: CGWindowID) -> Bool {
        isAwaitingTitleActivation(process: target.capturedProcessIdentity, foreground: target.isForeground, window: window)
    }

    func isAwaitingTitleActivation(process: NativeProcessIdentity?, foreground: Bool, window: CGWindowID) -> Bool {
        guard !foreground, let process, let receipt = prepared[process.pid] else { return false }
        return receipt.process == process && receipt.window == window && receipt.awaitingTitleActivation
    }

    private func observeWorkspaceInterruptions() {
        guard interruptionObservers.isEmpty else { return }
        for (lost, resumed) in [
            (NSWorkspace.sessionDidResignActiveNotification, NSWorkspace.sessionDidBecomeActiveNotification),
            (NSWorkspace.willSleepNotification, NSWorkspace.didWakeNotification),
        ] {
            for name in [lost, resumed] {
                let observer = workspaceNotifications.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                    MainActor.assumeIsolated { self?.workspaceChanged(name, interruption: lost) }
                }
                interruptionObservers.append(observer)
            }
        }
        // A service can begin observing after AppKit's initial switch-out notification.
        if let value = currentSession()?[kCGSessionOnConsoleKey],
           CFGetTypeID(value as CFTypeRef) == CFBooleanGetTypeID(), value as? Bool == false {
            interruptions.insert(NSWorkspace.sessionDidResignActiveNotification)
        }
    }

    private func workspaceChanged(_ name: Notification.Name, interruption: Notification.Name) {
        workspaceEpoch &+= 1
        if name == interruption { interruptions.insert(interruption) } else { interruptions.remove(interruption) }
        // The return boundary also covers a driver that first observed the workspace during the gap.
        invalidatePreparation(trigger: name.rawValue)
    }

    func observe(_ pid: pid_t) {
        observeWorkspaceInterruptions()
        guard canRememberPreparation else { return }
        if activationObserver == nil {
            activationObserver = workspaceNotifications.addObserver(
                forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
            ) { [weak self] notification in
                let activated = notification.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
                MainActor.assumeIsolated {
                    self?.workspaceActivationChanged(activated)
                }
            }
        }
        // Without an incarnation, an AX callback cannot identify which posted
        // lease it may retire. Session teardown can still release its bookkeeping.
        guard let process = NativeProcessIdentity.read(pid) else { return }
        if let prior = observers[pid] {
            // A known new incarnation needs its own AX observer, never an old
            // PID cache. A failed query above does not establish replacement.
            guard prior.process != process else { return }
            CFRunLoopRemoveSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(prior.observer), .commonModes)
            observers.removeValue(forKey: pid)
            prepared.removeValue(forKey: pid)
            if let previous = localActivations.take(pid) {
                diagnoseLease(previous, trigger: "observe", outcome: "dropped", reason: "processChanged")
            }
        }
        var observer: AXObserver?
        guard
            AXObserverCreate(
                pid,
                { observer, element, notification, context in
                    guard let context else { return }
                    MainActor.assumeIsolated {
                        var pid: pid_t = 0
                        if AXUIElementGetPid(element, &pid) == .success {
                            let coordinator = Unmanaged<SyntheticFocusCoordinator>.fromOpaque(context).takeUnretainedValue()
                            coordinator.applicationActivityChanged(pid, observer: observer, notification: notification)
                        }
                    }
                }, &observer) == .success, let observer
        else { return }
        let root = AXUIElementCreateApplication(pid)
        let context = Unmanaged.passUnretained(self).toOpaque()
        // Content/editor focus changes do not invalidate window transport or blur
        // a newly created editor. Deactivation invalidates only this process.
        guard
            AXObserverAddNotification(observer, root, kAXApplicationDeactivatedNotification as CFString, context)
                == .success
        else { return }
        _ = AXObserverAddNotification(observer, root, kAXApplicationActivatedNotification as CFString, context)
        CFRunLoopAddSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(observer), .commonModes)
        observers[pid] = ProcessObserver(observer: observer, process: process)
    }

    private func applicationActivityChanged(_ pid: pid_t, observer: AXObserver, notification: CFString) {
        guard let registered = observers[pid], CFEqual(registered.observer, observer) else { return }
        if notification as String == kAXApplicationActivatedNotification {
            observers[pid]?.activation.didActivate()
            return
        }
        guard notification as String == kAXApplicationDeactivatedNotification else { return }
        invalidateActivity(registered.process)
        prepared.removeValue(forKey: pid)
        // The provider already reported deactivation. End ownership without
        // sending another notification or affecting a newly foreground app.
        if let process = localActivations.take(pid, matching: registered.process) {
            diagnoseLease(process, trigger: "applicationDeactivated", outcome: "dropped", reason: "providerDeactivated")
        }
    }

    private func workspaceActivationChanged(_ activated: NSRunningApplication?) {
        // A change elsewhere does not revoke this process's internal receiver.
        // The native input unit still samples current key-window/receiver facts
        // before delivery. Only the newly active target's old preparation is
        // superseded here; provider deactivation owns its independent invalidation.
        // Workspace notifications can be queued across a completed background
        // preparation and foreground return. There is no occurrence timestamp,
        // so an old notification cannot invalidate freshly confirmed preparation
        // once its application is no longer actually foreground.
        guard let activated, !activated.isTerminated,
            let registered = NSRunningApplication(processIdentifier: activated.processIdentifier),
            registered.isEqual(activated), registered.launchDate == activated.launchDate,
            let process = NativeProcessIdentity.read(activated.processIdentifier)
        else { return }
        // A queued takeover can precede a return to another app. Retire cleanup
        // rights even if fresh window preparation can still be used for input.
        guard foregroundPID() == process.pid else {
            sharedUses[process]?.invalidateCleanup()
            return
        }
        invalidateActivity(process)
        if prepared[process.pid]?.process == process {
            prepared.removeValue(forKey: process.pid)
        }
        if let retired = localActivations.takeForWorkspaceActivation(process) {
            diagnoseLease(retired, trigger: "workspaceActivationChanged", outcome: "dropped", reason: "workspaceActivated")
        }
    }

    private func diagnoseLease(
        _ process: NativeProcessIdentity, trigger: String, outcome: String, reason: String, effect: String = "none"
    ) {
        let recording = trigger == "recordPosted"
        diagnose([
            "kind": "synthetic_local_activation_lease", "phase": recording ? "recordPosted" : "retired",
            "trigger": trigger,
            "targetPID": process.pid, "processIncarnation": process.incarnation, "outcome": outcome,
            "reason": reason, "effect": effect, "confirmation": "unavailable",
            "transport": "process",
            "mechanism": "processApplicationActivation"
        ] as [String: Any])
    }

    func invalidatePreparation(trigger: String = "observationInterrupted") {
        owners.invalidateObservation()
        let desktop = sharedUses.isEmpty ? nil : DesktopLease.tryAcquireForObservation()
        for shared in sharedUses.values {
            shared.invalidateObservation()
            if desktop != nil { _ = shared.retire() }
        }
        sharedUses.removeAll()
        desktop?.release()
        for record in observers.values {
            CFRunLoopRemoveSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(record.observer), .commonModes)
        }
        observers.removeAll()
        prepared.removeAll()
        if let activationObserver { workspaceNotifications.removeObserver(activationObserver) }
        activationObserver = nil
        // The requested operation may have left a menu/editor open for the next
        // caller. Session teardown releases our observers and records, not that
        // application effect. There is no paired input to release for subtype 1.
        for process in localActivations.takeAll() {
            diagnoseLease(process, trigger: trigger, outcome: "dropped", reason: "trackingEnded")
        }
    }

    func stop(afterStoppingCaptureOf windows: Set<CGWindowID> = []) async {
        let deadline = cleanupDeadline
        if !windows.isEmpty {
            // ScreenCaptureKit can finish stopping while its sharing panel is
            // still visible. Give it time to leave before acquiring the desktop.
            // A real second window still disqualifies the final cleanup.
            let capturedRows = sharedUses.compactMap { process, shared -> (pid_t, CGWindowID)? in
                guard shared.retainedRow != nil, let record = shared.evidence, record.observed, !record.preserve,
                      let row = record.row, windows.contains(row.window), shared.allowsCleanup(for: record.epoch)
                else { return nil }
                return (process.pid, row.window)
            }
            let until = min(deadline, ProcessInfo.processInfo.systemUptime + 0.10)
            while !Task.isCancelled, ProcessInfo.processInfo.systemUptime < until,
                  capturedRows.contains(where: { pid, window in
                      guard let visible = NativeRowActivityCleanup.visibleWindowIDs(of: pid) else { return false }
                      return visible.count > 1 && visible.contains(window)
                  }) {
                try? await Task.sleep(for: .milliseconds(10))
            }
        }
        let desktop = await cleanupLease(ifNeeded: !sharedUses.isEmpty, until: deadline)
        for process in Array(sharedUses.keys) {
            _ = releasePreparation(process, coordinatesDesktop: desktop != nil, until: deadline)
        }
        desktop?.release()
        invalidatePreparation(trigger: "sessionStop")
        for observer in interruptionObservers { workspaceNotifications.removeObserver(observer) }
        interruptionObservers.removeAll()
        interruptions.removeAll()
        owners = NativeApplicationUseOwners()
        sharedUses.removeAll()
    }
}
