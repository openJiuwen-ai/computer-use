// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Local before/after-input phases borrow the operation's one foreground owner.
/// Optional restitution never changes requested-input admission or replay.
@MainActor final class NativeForegroundRestorationScope {
    @TaskLocal static var current: NativeForegroundRestorationScope?

    enum Outcome: String { case notNeeded, restored, ownershipLost, retained, unavailable, failed, unknown }
    enum InputState { case notDispatched, completed, releasedPasteModifier, uncertain }
    struct State {
        var foregroundPID: pid_t?
        var originalCurrent: Bool
        var targetCurrent: Bool
        var activity: [UInt32]
        var externalActivation: Bool
        var originalWindowCurrent: Bool = true
        var focusedWindow: NativeForegroundWindow? = nil
        var originalForegroundObservations: UInt = 0
    }

    let target: NativeProcessIdentity?
    private let responsibility: NativeForegroundResponsibility
    private let localResponsibility: Bool
    private var original: NativeProcessIdentity? { responsibility.original }
    private var initialActivity: [UInt32] { responsibility.expectedActivity }
    private var touched = false
    private var finished = false
    private var restored = false
    private var activationUnsettled = false
    private var recoverOriginalActivation = false
    private let afterInput: Bool
    private let inputState: @MainActor () -> InputState
    private let presentation: @MainActor () throws -> NativeForegroundResult.Presentation
    private var beforeInputWindows: Set<CGWindowID>?
    private var servicePID: pid_t?
    private var selectedLocalWindow: NativeForegroundWindow?
    private var selectionReturned = false
    var borrowingLocalWindow: Bool { selectedLocalWindow != nil && !finished }
    private let visibleWindows: @MainActor (pid_t, pid_t?) -> Set<CGWindowID>?
    private let onPreparation: @MainActor (String) -> Void
    private let onCleanupUnknown: @MainActor () -> Void

    init(
        target: NativeProcessIdentity?,
        onPreparation: @escaping @MainActor (String) -> Void,
        onCleanupUnknown: @escaping @MainActor () -> Void,
        afterInput: Bool, inputState: @escaping @MainActor () -> InputState,
        presentation: @escaping @MainActor () throws -> NativeForegroundResult.Presentation,
        visibleWindows: @escaping @MainActor (pid_t, pid_t?) -> Set<CGWindowID>? = NativeForegroundRestorationScope.visibleWindows
    ) {
        self.target = target
        self.visibleWindows = visibleWindows
        self.afterInput = afterInput
        self.inputState = inputState
        self.presentation = presentation
        let owner = NativeForegroundResponsibility.current
        responsibility = owner ?? NativeForegroundResponsibility()
        localResponsibility = owner == nil
        self.onPreparation = onPreparation
        self.onCleanupUnknown = onCleanupUnknown
    }

    func record(_ effect: NativePreparationEffect) {
        if effect.kind == .windowSelection, effect.phase == .returned,
            let selectedLocalWindow, selectedLocalWindow.id == effect.window {
            selectionReturned = true
        }
        if effect.phase == .willSend {
            touched = true
            responsibility.recordPotentialForegroundEffect(target: target)
            switch effect.kind {
            case .focusNotification, .passiveTitle, .receiverFocus, .windowSelection:
                responsibility.recordLocalFocusPost(to: target)
            case .foregroundActivation, .menuContext, .viewport:
                break
            }
        }
    }

    func willActivate(recoverOriginal: Bool = false) {
        guard !finished else { return }
        if recoverOriginal { recoverOriginalActivation = true }
        touched = true
        responsibility.recordPotentialForegroundEffect(target: target, foreground: true)
    }

    func claimLocalWindowSelection(previous: NativeForegroundWindow, selected: NativeForegroundWindow) throws {
        guard afterInput, !finished, let target else {
            throw NativePreparationUnavailable(description: "local window selection has no input restoration scope")
        }
        responsibility.recordPotentialForegroundEffect(target: target)
        let current = responsibility.state(target: target)
        guard responsibility.original == target, previous.matches(responsibility.originalWindow),
            current.foregroundPID == target.pid, current.originalWindowCurrent
        else { throw NativePreparationUnavailable(description: "the original foreground window changed") }
        selectedLocalWindow = selected
        touched = true
        try validateLocalWindowSelection()
    }

    // The same editor can confirm consumption even if the connection closes
    // during release. Neither a posted V nor a complete release alone suffices.
    private weak var localPaste: NativeExecutionReceipt?

    func observeLocalPaste(
        _ receipt: NativeExecutionReceipt, restoration: PasteboardTransaction.RestoreResult, mainKeyPosted: Bool
    ) {
        guard selectedLocalWindow != nil, restoration != .notUsed else { return }
        if mainKeyPosted {
            guard receipt.pasteEditObserved, restoration == .unchanged || restoration == .restored else { return }
        }
        localPaste = receipt
    }

    var restorationInput: InputState {
        let current = inputState()
        guard current == .uncertain, let receipt = localPaste, !receipt.pasteEditObserved,
            receipt.clipboardOwnershipLost || RequestDiagnostics.lifetime?.disconnected == true,
            receipt.acceptedCount == 1, receipt.cleanup == "complete"
        else { return current }
        return .releasedPasteModifier
    }

    func validateLocalWindowSelection(requireSelected: Bool = false) throws {
        try responsibility.checkRestoration()
        let current = state()
        let activity = responsibility.activityState(current.activity)
        if activity == .userActivity, selectedLocalWindow?.matches(current.focusedWindow) == true {
            // Reinspection would now see the window we borrowed as an
            // ordinary ready receiver and send a second, unowned attempt.
            throw NativeReceiverContinuity.Lost(
                description: "user input interrupted the temporary keyboard handoff", code: .inputUnavailable)
        }
        guard current.originalCurrent, current.targetCurrent, !current.externalActivation,
            current.foregroundPID == target?.pid, activity == .settled,
            !requireSelected || selectedLocalWindow?.matches(current.focusedWindow) == true
        else { throw NativePreparationUnavailable(description: "local window selection lost the keyboard context") }
    }

    enum DirectedInput {
        case write
        case click(window: CGWindowID? = nil)
        case dialogPress(CGWindowID)
    }

    private var directedInput: DirectedInput?
    private var directedWindow: CGWindowID? {
        switch directedInput {
        case .click(let window): return window
        case .dialogPress(let window): return window
        case .write, nil: return nil
        }
    }
    private var releasedAt: TimeInterval?
    private var originalAtRelease = false
    var canFinishAfterObservation: Bool {
        switch directedInput {
        case .click, .dialogPress: return inputState() == .completed
        case .write, nil: return false
        }
    }

    /// WindowServer may publish the click's result after execute returns.
    /// A notification alone never proves a switch or grants restitution.
    var needsReturnDuringObservation: Bool {
        guard originalAtRelease, let target, responsibility.retainedPresentation == nil else { return false }
        return responsibility.foregroundAfterLocalPost() == target.pid
    }

    /// Re-sample the same click's original desktop at the end of its caller's
    /// observation. Keep the original opener and pre-input window catalogue.
    func finishAfterObservation(receipt: NativeExecutionReceipt) async throws {
        try await NativeForegroundResponsibility.$current.withValue(responsibility) {
            if let original, let target, let directedWindow, let releasedAt,
                beforeInputWindows?.contains(directedWindow) == true,
                !responsibility.hasForegroundObligation, responsibility.retainedPresentation == nil {
                try await NativeMenuPresentationSettlement.afterWithdrawal(
                    window: directedWindow, released: releasedAt, deadline: RequestDiagnostics.deadline ?? .infinity,
                    visible: { visibleWindows(target.pid, servicePID) },
                    stillOriginal: { responsibility.foregroundAfterLocalPost() == original.pid },
                    check: responsibility.checkRestoration)
            }
            let tail = NativeForegroundRestorationScope(
                target: target, onPreparation: receipt.recordPreparation, onCleanupUnknown: receipt.recordCleanupUnknown,
                afterInput: true, inputState: { .completed }, presentation: presentation, visibleWindows: visibleWindows)
            tail.touched = true
            tail.beforeInputWindows = beforeInputWindows
            tail.servicePID = servicePID
            _ = try await Self.$current.withValue(tail) { try await tail.finish() }
            if let activity = NativeInputActivity.current { responsibility.report(to: activity) }
        }
    }

    func willDispatchInput(preparedServicePID: pid_t? = nil, directed: DirectedInput? = nil) {
        guard afterInput, !finished, let target else { return }
        if let directed {
            // An already active recipient can request the actual foreground
            // while handling a press or key, with no SDK preparation at all.
            responsibility.recordPotentialForegroundEffect(target: target)
            if let original, original != target {
                directedInput = directed
                touched = true
            }
        }
        if let preparedServicePID {
            // A prepared service click can activate its presenter on down.
            // Retain the pre-input windows for optional cleanup in that case.
            servicePID = preparedServicePID
            beforeInputWindows = visibleWindows(target.pid, preparedServicePID)
            return
        }
        guard touched || responsibility.hasForegroundObligation || hasLocalFocusPost else { return }
        // AXMain/AXFocused can change the concrete foreground window without
        // an application activation. Sample after preparation, before choosing
        // result inspection; the pre-preparation obligation may still be false.
        _ = responsibility.state(target: target)
        guard shouldInspectBackgroundResult else { return }
        beforeInputWindows = visibleWindows(target.pid, servicePID)
    }

    var shouldInspectBackgroundResult: Bool { directedInput != nil || hasLocalFocusPost || responsibility.hasForegroundObligation }

    private var hasLocalFocusPost: Bool {
        guard let target else { return false }
        return responsibility.localFocusPost?.process == target
    }

    /// Changing local focus can change the system foreground
    /// after preparation returned. Examine its settling interval, then let
    /// the selected mechanism revalidate its receiver before business input.
    func localPostNeedsReturnBeforeInput() async throws -> Bool {
        guard hasLocalFocusPost, let post = responsibility.localFocusPost,
              let original, let target,
              responsibility.retainedPresentation == nil else { return false }
        return try await observeForegroundChange(from: original.pid, until: post.settleUntil) == target.pid
    }

    private func observeForegroundChange(from pid: pid_t, until limit: TimeInterval) async throws -> pid_t? {
        let until = min(limit, (RequestDiagnostics.deadline ?? .infinity) - NativeApplicationContextUnit.minimumWriteBudget)
        var front = responsibility.foregroundAfterLocalPost()
        while front == pid,
              ProcessInfo.processInfo.systemUptime + 0.006 < until {
            try responsibility.checkRestoration()
            try await Task.sleep(for: .milliseconds(5))
            front = responsibility.foregroundAfterLocalPost()
        }
        return front
    }

    @discardableResult func returnBeforeBackgroundInput() async throws -> Bool {
        guard try await localPostNeedsReturnBeforeInput(), let original, let target else { return false }
        return try await restoreOwnedForeground(original, target)
    }

    /// The pre-input catalogue remains relevant only while this borrower is still in front.
    func windowsWhileBorrowed() -> Set<CGWindowID>? {
        guard !finished, let target, let beforeInputWindows,
            responsibility.foregroundAfterLocalPost() == target.pid else { return nil }
        return beforeInputWindows
    }

    static func visibleWindows(_ pid: pid_t, servicePID: pid_t?) -> Set<CGWindowID>? {
        guard let rows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]] else { return nil }
        return Set(rows.compactMap { row in
            guard let owner = (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value,
                  owner == pid || owner == servicePID else { return nil }
            return (row[kCGWindowNumber as String] as? NSNumber)?.uint32Value
        })
    }

    func resultDecision(_ pid: pid_t) -> NativeForegroundResult.Decision {
        func unknown(_ reason: String, added: Set<CGWindowID> = []) -> NativeForegroundResult.Decision {
            if NativeInputActivity.windowOrderDetailsEnabled {
                diagnose(["kind": "foreground_result_unknown", "reason": reason, "targetPID": pid,
                          "servicePID": servicePID as Any? ?? NSNull(), "addedWindows": added.sorted()])
            }
            return .unknownResult
        }
        do {
            try responsibility.checkRestoration()
            if let retained = try responsibility.sampleRetainedPresentation() {
                switch retained {
                case .present: return .transientResult
                case .unknown: return unknown("retainedPresentation")
                case .absent: break
                }
            }
            switch try presentation() {
            case .present:
                responsibility.retainPresentation(presentation)
                return .transientResult
            case .unknown: return unknown("recipientPresentation")
            case .absent: break
            }
            guard let beforeInputWindows, let after = visibleWindows(pid, servicePID) else { return unknown("windowSample") }
            let added = after.subtracting(beforeInputWindows)
            guard !added.isEmpty else { return .noTransientResult }
            let root = AXUIElementCreateApplication(pid)
            AXUIElementSetMessagingTimeout(root, 0.1)
            guard let windows = AXAccess.forwardMembers(AXAccess.read(root, kAXWindowsAttribute).value) else {
                return unknown("applicationWindows", added: added)
            }
            var facts = [NativeForegroundResult.Window]()
            for window in windows {
                try responsibility.checkRestoration()
                guard let id = BackgroundEvents.nativeWindowID(window), added.contains(id) else { continue }
                AXUIElementSetMessagingTimeout(window, 0.05)
                let role = AXAccess.read(window, kAXRoleAttribute).value as? String
                let subrole = AXAccess.read(window, kAXSubroleAttribute).value as? String
                let modal = [kAXDialogSubrole, kAXSystemDialogSubrole].contains(subrole ?? "")
                    ? AXAccess.read(window, kAXModalAttribute).value as? Bool : nil
                facts.append(.init(id: id, role: role, subrole: subrole, modal: modal))
            }
            let decision = NativeForegroundResult.decide(before: beforeInputWindows, after: after, windows: facts, knownTransient: false)
            return decision == .unknownResult ? unknown("newWindowPresentation", added: added) : decision
        } catch { return unknown("inspectionInterrupted") }
    }

    /// The actual phase composition is exercised without desktop input. Only
    /// presented content stays intact; completion need not create a new window.
    static func finishPhase(
        input: InputState, activity: NativeForegroundResponsibility.ActivityState,
        inspect: () -> NativeForegroundResult.Decision,
        restore: () async throws -> Bool, retain: (String) -> Void
    ) async rethrows -> Bool {
        if input == .uncertain { retain("inputProgressUnconfirmed"); return false }
        if activity == .userActivity { retain("userTakeover"); return false }
        if activity == .ownInputPending { retain("ownHIDCounterPending"); return false }
        if input == .releasedPasteModifier, inspect() != .noTransientResult {
            retain("interruptedPastePresentation")
            return false
        }
        if input == .completed {
            // A native menu action can return while its closing animation is
            // still presented. Only an interaction retained before this input
            // has that settling obligation. Opening a fresh menu returns at
            // once and keeps the requested menu; this never sends more input.
            let continuation = NativeForegroundResponsibility.current.flatMap {
                $0.retainedPresentation != nil ? $0 : nil
            }
            var decision = inspect()
            if decision == .transientResult, let continuation {
                do {
                    let settled = try await NativeMenuPresentationSettlement.wait(
                        initiallyPresented: true, deadline: RequestDiagnostics.deadline ?? .infinity,
                        check: continuation.checkRestoration,
                        presented: { decision = inspect(); return decision == .transientResult })
                    diagnose(["kind": "foreground_result_settle", "samples": settled.samples,
                              "durationMs": settled.elapsed * 1000, "result": decision.rawValue])
                } catch {
                    retain("presentationSettleUnconfirmed")
                    return false
                }
            }
            if decision == .transientResult {
                retain(decision.rawValue)
                return false
            }
            if decision == .unknownResult {
                // Preserve a previously observed open interaction until its
                // disappearance can be verified. An inconclusive first probe
                // does not itself establish a claim on the user's foreground.
                if NativeForegroundResponsibility.current?.retainedPresentation != nil {
                    retain("previouslyObservedPresentationUnconfirmed")
                    return false
                }
                diagnose(["kind": "foreground_return", "reason": "completedInputPresentationUnknown"])
            }
        }
        return try await restore()
    }

    private func state() -> State {
        var current = responsibility.state(target: target)
        if let selectedLocalWindow, !current.originalWindowCurrent, let focused = current.focusedWindow,
            !selectedLocalWindow.matches(focused) {
            current.externalActivation = true
        }
        return current
    }

    @discardableResult func finish(
        raiseOnDisconnect: (NativeForegroundWindow, () -> Bool, () -> Void) -> AXError = { original, owns, invoked in
            AXMessaging.performAction(allowCall: owns, original.element, kAXRaiseAction as CFString,
                                       window: original.id, timeout: 0.05, onCall: invoked)
        }
    ) async throws -> Bool {
        if finished {
            try requireSettledActivation()
            return restored
        }
        finished = true
        if canFinishAfterObservation { releasedAt = ProcessInfo.processInfo.systemUptime }
        defer { stopObserving() }
        guard touched || servicePID != nil || responsibility.hasForegroundObligation || hasLocalFocusPost else {
            recordOutcome(.notNeeded)
            return false
        }
        // Preserve a proven open interaction while the menu mechanism consumes it.
        if !afterInput && responsibility.retainedPresentation != nil {
            recordOutcome(.retained)
            return false
        }
        guard let original, let target else {
            recordOutcome(.unavailable)
            return false
        }
        if afterInput {
            // A returning dialog press can hand focus back to the parent
            // on the next event-loop turn. Catch that switch before the
            // caller's (potentially much longer) postwrite read.
            if case .dialogPress = directedInput, let releasedAt, responsibility.retainedPresentation == nil {
                _ = try await observeForegroundChange(from: original.pid, until: releasedAt + 0.04)
            }
            let current = state()
            if !current.originalCurrent || !current.targetCurrent {
                recordOutcome(.unavailable)
                return false
            }
            if current.externalActivation {
                recordOutcome(.ownershipLost)
                diagnose(["kind": "foreground_return", "reason": "userTakeover", "targetPID": target.pid])
                return false
            }
            if current.foregroundPID == original.pid && current.originalWindowCurrent {
                originalAtRelease = canFinishAfterObservation
                recordOutcome(.notNeeded)
                return false
            }
            // On EOF there is no authority for further application activation.
            // We may return this same-app loan after a released Command prefix
            // or a locally observed edit. Preserve any newer user interaction
            // or presentation, including one arriving at the AX boundary.
            let progress = restorationInput
            let observedPaste = localPaste?.pasteEditObserved == true && localPaste?.acceptedCount == 2
                && localPaste?.cleanup == "complete"
            if selectionReturned, let selectedLocalWindow, original == target, let previous = responsibility.originalWindow,
                progress == .notDispatched || progress == .releasedPasteModifier || observedPaste,
                responsibility.retainedPresentation == nil, RequestDiagnostics.lifetime?.disconnected == true {
                func ownsLoan() -> Bool {
                    if progress == .releasedPasteModifier || observedPaste {
                        guard let beforeInputWindows, let visible = visibleWindows(target.pid, servicePID),
                            visible.isSubset(of: beforeInputWindows) else { return false }
                    }
                    let sample = self.state()
                    return selectedLocalWindow.matches(sample.focusedWindow)
                        && Self.ownsForeground(sample, targetPID: target.pid, initialActivity: self.initialActivity)
                }
                guard ownsLoan() else { recordOutcome(.ownershipLost); return false }
                var invoked = false
                let status = NativeInputActivity.$stage.withValue(.cleanup) {
                    raiseOnDisconnect(previous, ownsLoan) {
                        invoked = true
                        self.onPreparation("return original foreground window")
                    }
                }
                let now = state()
                guard Self.ownsForeground(now, targetPID: target.pid, initialActivity: initialActivity) else {
                    recordOutcome(.ownershipLost)
                    return false
                }
                restored = invoked && status == .success && now.originalWindowCurrent
                recordOutcome(restored ? .restored : .unknown)
                return restored
            }
            return try await Self.finishPhase(
                input: progress, activity: responsibility.activityState(current.activity),
                inspect: { self.resultDecision(target.pid) }, restore: { try await self.restoreOwnedForeground(original, target) },
                retain: { reason in
                    self.recordOutcome(.retained)
                    diagnose(["kind": "foreground_return", "reason": reason, "targetPID": target.pid,
                              "originalPID": original.pid, "phase": "afterInput"])
                })
        }
        // A separate prepare_receiver can return long before the next native
        // command. Settle its cold post here, sharing the same absolute
        // interval with the final pre-input check. Keep cleanup on cancellation.
        if hasLocalFocusPost {
            do { _ = try await localPostNeedsReturnBeforeInput() }
            catch {
                _ = try await restoreOwnedForeground(original, target)
                throw error
            }
        }
        if responsibility.activityState(state().activity) == .ownInputPending {
            recordOutcome(.unknown)
            diagnose(["kind": "foreground_return", "reason": "ownHIDCounterPending",
                      "targetPID": target.pid, "originalPID": original.pid, "phase": "beforeInput"])
            return false
        }
        return try await restoreOwnedForeground(original, target)
    }

    var restorationDetail: String {
        afterInput && inputState() != .notDispatched
            ? "return original foreground after requested input" : "return original foreground before background input"
    }

    static func awaitOriginal(
        foreground: () -> Bool, active: () -> Bool, check: () throws -> Void,
        recover: () throws -> Void, wait: () async throws -> Void
    ) async throws {
        for _ in 0..<24 {
            try check()
            if foreground() {
                if active() { break }
            } else { try recover() }
            try await wait()
        }
        guard foreground() else {
            throw DriverError("original foreground activation is still pending", code: .executionUnknown,
                              effect: .possible)
        }
    }

    private func restoreOwnedForeground(_ original: NativeProcessIdentity, _ target: NativeProcessIdentity) async throws -> Bool {
        if selectedLocalWindow != nil {
            let current = state()
            if current.foregroundPID == target.pid, current.focusedWindow == nil {
                recordOutcome(.unknown)
                return false
            }
        }
        return try await settleReturn(original, target,
            activate: { [self] in
                guard let application = NSRunningApplication(processIdentifier: original.pid) else { return false }
                // A transient foreground can become a background-only process
                // as soon as its window resigns. It cannot be activated again.
                guard original == target || application.activationPolicy != .prohibited else { return false }
                let background = BackgroundTarget(application)
                guard background.capturedProcessIdentity == original else { return false }
                let detail = restorationDetail
                let check: @MainActor () throws -> Void = {
                        try self.responsibility.checkRestoration()
                        let current = self.state()
                        guard current.originalCurrent, current.targetCurrent,
                            [original.pid, target.pid].contains(current.foregroundPID ?? 0),
                            !current.externalActivation, current.activity == self.initialActivity
                        else { throw DriverError("foreground preparation ownership ended", code: .inputUnavailable) }
                    }
                // Some regular applications acknowledge the request but stay behind.
                // Stop at an intervening activation, including a switch back to this app.
                var recovery: ForegroundActivation.Recovery?
                if recoverOriginalActivation, application.activationPolicy == .regular,
                    original != target, responsibility.originalWindow != nil {
                    recovery = ForegroundActivation.Recovery(center: NSWorkspace.shared.notificationCenter) {
                        Self.ownsForeground(self.state(), targetPID: target.pid, initialActivity: self.initialActivity)
                    }
                }
                defer { recovery?.stop() }
                let handback = NativeInputAuthorization.globalInputRequested || !SyntheticFocusEvents.compatibilityEnabled ? nil :
                    responsibility.activityForReturn(for: target, input: inputState())
                let receipt = self.state().foregroundPID != original.pid ? try await ForegroundActivation.request(
                    background, check: check, onCleanupUnknown: onCleanupUnknown, handback: handback) : nil
                // The activation adapter owns actual invoked/unknown evidence.
                // A scope-level willSend before its ownership checks would
                // leave a false pending click effect when the user takes over.
                if receipt?.invoked == true {
                    onPreparation(detail)
                    // The original may have withdrawn during the helper call.
                    if original != target, application.activationPolicy == .prohibited,
                       self.state().foregroundPID != original.pid { return false }
                }
                if receipt?.invoked == true, let originalWindow = responsibility.originalWindow {
                    let started = ProcessInfo.processInfo.systemUptime
                    let deadline = min(RequestDiagnostics.deadline ?? .infinity, started + 0.6)
                    lazy var root = AXUIElementCreateApplication(original.pid)
                    try await Self.awaitOriginal(
                        foreground: { self.state().foregroundPID == original.pid }, active: { application.isActive },
                        check: check, recover: {
                            guard receipt?.accepted == true else { return }
                            _ = try recovery?.prepare(started: started, deadline: deadline, writable: { until in
                                try AXMessaging.read(root, until: until) {
                                    AXAccess.writable(root, kAXFrontmostAttribute).value
                                } == true
                            }, validate: {
                                try check()
                                try background.validate(input: true)
                                var owner: pid_t = 0
                                guard AXUIElementGetPid(originalWindow.element, &owner) == .success, owner == original.pid,
                                    AXAccess.read(originalWindow.element, kAXRoleAttribute).value != nil else {
                                    throw DriverError("original window ended before foreground return", code: .staleTarget)
                                }
                            }, request: { timeout in
                                try NativeInputActivity.$stage.withValue(.cleanup) {
                                    _ = try AXMessaging.setAttributeValue(
                                        root, kAXFrontmostAttribute as CFString, kCFBooleanTrue, window: originalWindow.id,
                                        timeout: timeout
                                    ) {
                                        try check()
                                        guard self.state().foregroundPID == target.pid else {
                                            throw NativePreparationUnavailable(description: "foreground changed during return")
                                        }
                                        onPreparation("return original foreground through accessibility")
                                    }
                                }
                            })
                        }, wait: { try await Task.sleep(for: .milliseconds(25)) })
                }
                let windowInvoked = try responsibility.originalWindow?.restore(
                    application, check: check, onPreparation: onPreparation) ?? false
                return receipt?.invoked == true || windowInvoked
            }, wait: { try await Task.sleep(for: .milliseconds(25)) })
    }

    func settleReturn(
        _ original: NativeProcessIdentity, _ target: NativeProcessIdentity,
        activate: () async throws -> Bool, wait: () async throws -> Void
    ) async throws -> Bool {
        if responsibility.unconfirmedActivityReturn == target {
            recordOutcome(.unknown)
            return false
        }
        let progress = inputState()
        let directedReturn = original != target && !NativeInputAuthorization.globalInputRequested
            && !recoverOriginalActivation && (progress == .notDispatched && hasLocalFocusPost
                || progress == .completed && afterInput)
        var deadline = RequestDiagnostics.deadline
        if directedReturn, progress == .notDispatched, let end = deadline {
            let until = end - NativeApplicationContextUnit.minimumWriteBudget
            guard until > ProcessInfo.processInfo.systemUptime else { return false }
            deadline = until
        }
        let outcome = await RequestDiagnostics.$deadline.withValue(deadline) {
            await Self.restore(
                originalPID: original.pid, targetPID: target.pid, touched: touched || responsibility.hasForegroundObligation,
                initialActivity: initialActivity, sample: state, check: responsibility.checkRestoration,
                activate: activate, wait: wait,
                onUnsettled: {
                    if directedReturn { self.responsibility.recordUnconfirmedActivityReturn(from: target) }
                    else { self.activationUnsettled = true }
                })
        }
        recordOutcome(outcome)
        restored = outcome == .restored
        try requireSettledActivation()
        return restored
    }

    private func requireSettledActivation() throws {
        try Self.requireSettledActivation(activationUnsettled)
    }

    static func requireSettledActivation(_ unsettled: Bool) throws {
        guard !unsettled else {
            throw DriverError(
                "foreground return may still be pending",
                code: .executionUnknown, effect: .possible,
                next: "observe the original target; do not replay an unconfirmed activation")
        }
    }

    private func recordOutcome(_ outcome: Outcome) {
        responsibility.recordRestoration(outcome)
        NativeInputActivity.current?.recordForegroundRestoration(
            outcome.rawValue, originalPID: original?.pid, targetPID: target?.pid)
    }

    private func stopObserving() {
        if localResponsibility { responsibility.stop() }
    }

    static func ownsForeground(_ state: State, targetPID: pid_t, initialActivity: [UInt32]) -> Bool {
        state.originalCurrent && state.targetCurrent && state.foregroundPID == targetPID
            && !state.externalActivation && state.activity == initialActivity
    }

    /// The same bounded restoration is exercised with deterministic native
    /// ports. A missing/changed owner skips this optional effect, not the input.
    static func restore(
        originalPID: pid_t, targetPID: pid_t, touched: Bool, initialActivity: [UInt32],
        sample: () -> State, check: () throws -> Void, activate: () async throws -> Bool,
        wait: () async throws -> Void, onUnsettled: () -> Void = {}
    ) async -> Outcome {
        guard touched else { return .notNeeded }
        let initial = sample()
        NativeInputActivity.current?.recordForegroundObservation(initial.foregroundPID)
        guard initial.originalCurrent, initial.targetCurrent else { return .unavailable }
        guard !initial.externalActivation, initial.activity == initialActivity else { return .ownershipLost }
        if initial.foregroundPID == originalPID && initial.originalWindowCurrent { return .notNeeded }
        guard initial.foregroundPID != nil else { return .unknown }
        guard ownsForeground(initial, targetPID: targetPID, initialActivity: initialActivity) else { return .ownershipLost }
        var beforeActivation: UInt?
        func finish(_ outcome: Outcome, current: State) -> Outcome {
            // A later user switch relinquishes ownership without undoing an
            // observed process return. Same-process window ordering still
            // requires the original window to be current.
            let returned = current.originalCurrent && current.foregroundPID == originalPID && current.originalWindowCurrent
            if let beforeActivation, !returned {
                let superseded = outcome == .ownershipLost && originalPID != targetPID
                    && current.originalForegroundObservations != beforeActivation
                if !superseded { onUnsettled() }
            }
            return outcome
        }
        do {
            try check()
            let armed = sample()
            guard ownsForeground(armed, targetPID: targetPID, initialActivity: initialActivity) else {
                return .ownershipLost
            }
            // From entry until a definite not-invoked result, the asynchronous
            // helper may have queued activation even if its receipt is lost.
            beforeActivation = armed.originalForegroundObservations
            do {
                guard try await activate() else { return .failed }
            } catch let failure as DriverError where failure.effect == nil
                && [.inputUnavailable, .staleTarget].contains(failure.code)
            {
                beforeActivation = nil
                return finish(.unknown, current: sample())
            } catch {
                // A lost helper receipt does not prove failure or withdrawal.
                // Give its queued request the same bounded observation as a
                // returned invocation. Cancellation/deadline is rechecked below.
            }
            // Shared check enforces the original request deadline. This local
            // bound gives an accepted asynchronous request time to settle, but
            // cannot extend the public call or start a later recovery watcher.
            for attempt in 0..<40 {
                try check()
                let current = sample()
                NativeInputActivity.current?.recordForegroundObservation(current.foregroundPID)
                guard current.originalCurrent, current.targetCurrent else { return finish(.unavailable, current: current) }
                guard !current.externalActivation, current.activity == initialActivity else {
                    return finish(.ownershipLost, current: current)
                }
                if current.foregroundPID == originalPID && current.originalWindowCurrent { return .restored }
                guard current.foregroundPID == targetPID || current.foregroundPID == originalPID else {
                    return finish(.ownershipLost, current: current)
                }
                if attempt < 39 { try await wait() }
            }
            return finish(.unknown, current: sample())
        } catch {
            // A check after dispatch can fail because the original target was
            // closed or the task cancelled. Neither withdraws queued activation.
            let current = sample()
            if current.externalActivation || current.activity != initialActivity {
                return finish(.ownershipLost, current: current)
            }
            return finish(.unknown, current: current)
        }
    }

    static func perform<T>(
        target: BackgroundTarget,
        onPreparation: @escaping @MainActor (String) -> Void,
        onCleanupUnknown: @escaping @MainActor () -> Void = {},
        afterInput: Bool = false, inputState: @escaping @MainActor () -> InputState = { .notDispatched },
        presentation: @escaping @MainActor () throws -> NativeForegroundResult.Presentation = { .absent },
        body: @MainActor () async throws -> T
    ) async throws -> T {
        // Even deferred pointer preparation must finish its own handback
        // before input. The enclosing scope still owns effects of the pair.
        if let current, !current.finished, current.target == target.capturedProcessIdentity,
            current.afterInput == afterInput {
            return try await body()
        }
        let scope = NativeForegroundRestorationScope(
            target: target.capturedProcessIdentity, onPreparation: onPreparation,
            onCleanupUnknown: onCleanupUnknown, afterInput: afterInput, inputState: inputState, presentation: presentation)
        @MainActor func run() async throws -> T { try await $current.withValue(scope) {
            do {
                let result = try await body()
                try await scope.finish()
                return result
            } catch {
                // Keep a pending restoration's effect classification even if
                // the original preparation also failed. No requested input has
                // happened inside this scope.
                try await scope.finish()
                throw error
            }
        } }
        if NativeForegroundResponsibility.current == nil {
            return try await NativeForegroundResponsibility.$current.withValue(scope.responsibility, operation: run)
        }
        return try await run()
    }
}
