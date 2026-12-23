// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

@MainActor protocol NativeApplicationContextInput {
    func prepare(
        requirement: NativeApplicationContextUnit.Requirement,
        check: @escaping @MainActor () throws -> Void, onPreparation: @escaping @MainActor (String) -> Void,
        onCleanupUnknown: @escaping @MainActor () -> Void,
        onNativePreparation: @escaping @MainActor (NativePreparationEffect) -> Void
    ) async throws -> NativeApplicationContextUnit.Outcome
}

/// Optional process-local application activity. Provider activity, actual
/// foreground and keyboard focus remain distinct.
@MainActor struct NativeApplicationContextUnit: NativeApplicationContextInput {
    struct State {
        var foregroundPID: pid_t?
        var reportedActive: Bool?
        var activityPending = false
        var needsProcessPost = false
    }
    enum Outcome: String { case skipped, unavailable, posted, activityObserved }
    enum Requirement: Equatable {
        case optional, objectWrite, activeWhenKnownInactive, windowActivation(CGWindowID), pointerActivity(CGWindowID)

        var window: CGWindowID? {
            switch self {
            case .pointerActivity(let window), .windowActivation(let window): return window
            case .optional, .objectWrite, .activeWhenKnownInactive: return nil
            }
        }

        var independentlyAddressed: Bool {
            switch self {
            case .objectWrite, .optional, .pointerActivity: return true
            case .activeWhenKnownInactive, .windowActivation: return false
            }
        }
    }
    let application: NSRunningApplication
    var commandWindow: CGWindowID?
    enum Use {
        case ordinary, addressedPointer, dialog(AXUIElement)

        // A dialog's own press never completes an earlier document's title step.
        var allowsProcessPost: Bool {
            switch self {
            case .ordinary, .addressedPointer: return true
            case .dialog: return false
            }
        }
    }
    var use: Use = .ordinary
    var beforeInactivePost: (@MainActor (pid_t) throws -> Bool)? = nil
    var allowsObjectPost: (@MainActor () throws -> Bool)? = nil

    static func activationWindow(
        _ requirement: Requirement, commandWindow: CGWindowID?, focusedWindow: () -> CGWindowID?
    ) -> CGWindowID? {
        if let window = requirement.window { return window }
        // A zero-number AppKit activation can cause the recipient to order
        // itself in front. Never substitute the user's other document.
        guard let commandWindow, commandWindow != 0, focusedWindow() == commandWindow else { return nil }
        return commandWindow
    }

    // A presented popup already has an interaction in progress. An earlier
    // title/row lease on a different window does not call for another post.
    static func presentedPopup(
        _ window: CGWindowID?, pid: pid_t, row: (CGWindowID) -> [String: Any]? = { WindowServerInfo.window($0) }
    ) -> Bool {
        guard let window, let info = row(window), NativePresentedMenu.isPopup(info, of: pid),
            (info[kCGWindowNumber as String] as? NSNumber)?.uint32Value == window
        else { return false }
        return (info[kCGWindowIsOnscreen as String] as? Bool) == true
    }

    /// A receipt bridges a missing provider answer. Neither kind of ordinary
    /// submission can override a new inactive answer, even before AX notifies us.
    static func reusePost(_ form: NativeActivationPost?, active: Bool?) -> Bool {
        active == nil && (form == .process || form == .focusedWindow)
    }

    static func isDialog(_ window: AXUIElement) -> Bool {
        let subrole = AXAccess.read(window, kAXSubroleAttribute).value as? String
        return [kAXDialogSubrole, kAXSystemDialogSubrole].contains(subrole ?? "")
            || AXAccess.read(window, kAXRoleAttribute).value as? String == kAXSheetRole
    }

    /// An activation naming a window can leave AppKit waiting for the first
    /// mouse down to make it key. A direct pointer needs that step completed
    /// before down. Qt's platform plugin handles the addressed notification
    /// itself and can raise its windows on a process-wide notification.
    static func needsProcessActivation(
        immediatePointer: Bool, standardWindow: Bool, locallyFocused: Bool?, qt: () -> Bool
    ) -> Bool {
        (immediatePointer || standardWindow && locallyFocused == false) && !qt()
    }

    private var immediatePointer: Bool {
        if case .addressedPointer = use { return true }
        return false
    }

    private func notificationWindow(
        _ requirement: Requirement, root: AXUIElement, process: NativeProcessIdentity
    ) -> CGWindowID? {
        // A modal button can be published under its parent document while
        // the application continues to report that document as focused.
        if case .dialog(let window) = use {
            guard let commandWindow, BackgroundEvents.nativeWindowID(window) == commandWindow,
                Self.isDialog(window) else { return nil }
            return commandWindow
        }
        return Self.activationWindow(requirement, commandWindow: commandWindow) {
            guard let focused = AXAccess.element(root, kAXFocusedWindowAttribute),
                  let id = BackgroundEvents.nativeWindowID(focused), id == commandWindow else { return nil }
            if requirement == .objectWrite {
                let standard = !immediatePointer
                    && AXAccess.read(focused, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole
                if Self.needsProcessActivation(
                    immediatePointer: immediatePointer, standardWindow: standard,
                    locallyFocused: standard ? AXAccess.read(focused, kAXFocusedAttribute).value as? Bool : nil,
                    qt: { NativeMappedInputProvider.qtCocoa.isLoaded(in: process) }
                ) { return nil }
            }
            return id
        }
    }

    static let minimumWriteBudget: TimeInterval = 0.15
    private static let keyboardQuietPeriod: TimeInterval = 0.15
    static var keyboardIdle: TimeInterval {
        min(CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: .keyDown),
            CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: .keyUp))
    }

    static func keyboardGapWait(idle: TimeInterval, remaining: TimeInterval) -> TimeInterval? {
        let gap = keyboardQuietPeriod - idle
        return gap > 0 && remaining - gap > minimumWriteBudget ? gap : nil
    }

    static func canPrepareObjectWrite(_ op: NativeOperation) -> Bool {
        let remaining = min(op.deadline, RequestDiagnostics.deadline ?? .infinity) - ProcessInfo.processInfo.systemUptime
        return remaining > minimumWriteBudget && NativeForegroundResponsibility.current?.retainedPresentation == nil
    }

    static func optionalPreparationUnavailable(_ failure: ClassifiedFailure) -> Bool {
        if let effect = (failure as? DriverError)?.effect, effect != .none { return false }
        return [.inputUnavailable, .observationIncomplete, .staleTarget, .permissionRequired, .unsupportedOperation]
            .contains(failure.code)
    }

    /// An addressed editor can request activation in AXFocused itself.
    /// Offer local activity only after the receiver's first readiness miss.
    static func beforeEditorFocus(
        _ editor: NativeSelectedTextUnit, op: NativeOperation, receipt: NativeExecutionReceipt,
        check: @MainActor () throws -> Void
    ) async throws -> Bool {
        guard editor.cellEditor == nil, editor.receiverRelation == nil, !BackgroundTarget(editor.application).isForeground
        else { return false }
        try check()
        let unit = Self(application: editor.application, commandWindow: BackgroundEvents.nativeWindowID(editor.window))
        let outcome = try await prepareObjectWrite(unit, op: op, receipt: receipt)
        return outcome == .posted || outcome == .activityObserved
    }

    /// An independently addressed write can proceed when optional local activity
    /// is unavailable. The selected mechanism still checks its original receiver.
    @discardableResult static func prepareObjectWrite(
        _ unit: (any NativeApplicationContextInput)?, op: NativeOperation, receipt: NativeExecutionReceipt,
        requirement: Requirement = .objectWrite
    ) async throws -> Outcome? {
        guard let unit, canPrepareObjectWrite(op) else { return nil }
        let check: @MainActor () throws -> Void = {
            try RequestDiagnostics.checkCancellation()
            try op.check(write: true)
        }
        do {
            let outcome = try await unit.prepare(
                requirement: requirement, check: check, onPreparation: receipt.recordPreparation,
                onCleanupUnknown: receipt.recordCleanupUnknown, onNativePreparation: receipt.recordOptionalActivity)
            receipt.click?.observeActionContext(outcome)
            return outcome
        } catch let error as ClassifiedFailure where optionalPreparationUnavailable(error) {
            // Failure of this borrowed host is local to preparation. Cancellation,
            // a real interruption and unconfirmed handback retain their semantics.
            try check()
            return .unavailable
        }
    }

    func prepare(
        requirement: Requirement,
        check: @escaping @MainActor () throws -> Void, onPreparation: @escaping @MainActor (String) -> Void,
        onCleanupUnknown: @escaping @MainActor () -> Void,
        onNativePreparation: @escaping @MainActor (NativePreparationEffect) -> Void
    ) async throws -> Outcome {
        let target = BackgroundTarget(application)
        try check()
        guard let process = target.capturedProcessIdentity else { return .unavailable }
        let coordinator = SyntheticFocusCoordinator.shared
        coordinator.retainUse(process)
        let prior = requirement == .objectWrite ? coordinator.currentActivationPost(target) : nil
        if requirement == .objectWrite {
            guard !target.isForeground else { return .skipped }
            guard NativeProcessIdentity.read(application.processIdentifier) == process else { return .skipped }
        }
        try target.validate(input: true)
        let root = AXUIElementCreateApplication(application.processIdentifier)
        let timeout = AXUIElementSetMessagingTimeout(root, requirement == .objectWrite ? 0.035 : 0.1)
        if requirement == .objectWrite && timeout != .success { return .unavailable }
        let desktop = requirement == .objectWrite ? NativeForegroundResponsibility.desktopSnapshot() : nil
        func sameDesktop() -> Bool {
            guard let desktop else { return false }
            let current = NativeForegroundResponsibility.desktopSnapshot()
            return current.foregroundPID == desktop.foregroundPID && current.activity == desktop.activity
        }
        var inactiveEpoch: UUID?
        func activity(_ reported: Bool?, afterPost: Bool) -> Bool? {
            guard requirement.independentlyAddressed || reported == true else { return reported }
            return coordinator.localActivity(reported, for: target, afterPost: afterPost)
        }
        func originalKeyWindowStillPrepared() -> Bool {
            guard let commandWindow, coordinator.hasPreparedWindow(process, window: commandWindow, needsKeyWindow: true),
                  let focused = AXAccess.element(root, kAXFocusedWindowAttribute) else { return false }
            return BackgroundEvents.nativeWindowID(focused) == commandWindow
        }
        let outcome = try await NativeForegroundRestorationScope.perform(
            target: target, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown
        ) {
          try await Self.prepare(
            pid: application.processIdentifier, requirement: requirement,
            sample: {
                let epoch = requirement.window == nil ? nil : coordinator.observationEpoch(process)
                let front = NSWorkspace.shared.frontmostApplication?.processIdentifier
                let active = activity(AXAccess.read(root, kAXFrontmostAttribute).value as? Bool, afterPost: false)
                inactiveEpoch = front != nil && front != process.pid && active == false ? epoch : nil
                // A window notification alone can publish AXFrontmost before content accepts a first click.
                // A completed title preparation can be reused while its original window is still key.
                let needsProcessPost = use.allowsProcessPost && prior == .window && active == true && !originalKeyWindowStillPrepared()
                    && !Self.presentedPopup(commandWindow, pid: process.pid)
                return State(foregroundPID: front, reportedActive: active, needsProcessPost: needsProcessPost)
            }, sampleWindowActivity: { remaining in
                let foregroundPID = NSWorkspace.shared.frontmostApplication?.processIdentifier
                guard AXUIElementSetMessagingTimeout(root, Float(min(remaining, 0.1))) == .success else {
                    return State(foregroundPID: foregroundPID)
                }
                let report = AXAccess.read(root, kAXFrontmostAttribute)
                let pending: Bool
                switch report {
                case .unavailable(.noValue), .unavailable(.cannotComplete): pending = true
                default: pending = false
                }
                return State(foregroundPID: foregroundPID, reportedActive: activity(report.value as? Bool, afterPost: true),
                             activityPending: pending)
            }, alreadyPosted: { active in
                if let activationWindow = requirement.window {
                    return coordinator.isAwaitingTitleActivation(target, window: activationWindow)
                }
                return Self.reusePost(coordinator.currentActivationPost(target), active: active)
            }, beforeInactivePost: beforeInactivePost,
            waitForKeyboardGap: {
                let remaining = (RequestDiagnostics.deadline ?? .infinity) - ProcessInfo.processInfo.systemUptime
                guard let delay = Self.keyboardGapWait(idle: Self.keyboardIdle, remaining: remaining), sameDesktop() else { return }
                diagnose(["kind": "object_activity", "phase": "wait", "reason": "recentKeyboardInput",
                          "targetPID": process.pid, "durationMs": delay * 1000])
                try await Task.sleep(for: .seconds(delay))
            }, allowObjectPost: {
                if let allowsObjectPost, try !allowsObjectPost() { return false }
                let unchanged = sameDesktop()
                guard unchanged, Self.keyboardIdle >= Self.keyboardQuietPeriod else {
                    diagnose(["kind": "object_activity", "phase": "skipped",
                              "reason": unchanged ? "recentKeyboardInput" : "desktopActivityChanged", "targetPID": process.pid])
                    return false
                }
                return true
            },
            addressedWindow: { notificationWindow(requirement, root: root, process: process) },
            make: { activationWindow in
                if activationWindow == nil && !use.allowsProcessPost { return nil }
                guard let event = SyntheticFocusEvents.applicationActivation(window: activationWindow) else { return nil }
                coordinator.observe(application.processIdentifier)
                return event
            },
            post: { event, activationWindow in
                // A process-wide notification can reorder ordinary windows
                // while the system foreground PID stays the same. Scope only
                // the optional order diagnostic to that process.
                let activity = NativeInputActivity.begin(
                    device: .focus, transport: .process, mechanism: "processApplicationActivationNotification",
                    pid: application.processIdentifier, window: activationWindow, event: event,
                    stage: .preparation,
                    windowOrderScope: activationWindow == nil ? .applicationWindows : .addressedWindow)
                // Only explicit title/row preparations own the corresponding
                // cleanup evidence. Addressing an ordinary write grants none.
                if let explicit = requirement.window {
                    coordinator.startActivity(process, window: explicit, inactiveEpoch: inactiveEpoch)
                }
                let postedEpoch = coordinator.submissionEpoch(process)
                event.postToPid(application.processIdentifier)
                let form: NativeActivationPost = requirement.window != nil ? .window
                    : activationWindow == nil ? .process : .focusedWindow
                coordinator.recordLocalActivationPosted(target, process: process, form: form, during: postedEpoch)
                activity?.returned()
            },
            captureOrder: {
                guard let commandWindow, let owner = NativeForegroundResponsibility.current,
                    owner.commandOrder == nil, !owner.hasForegroundObligation,
                    let order = NativeCommandWindowOrder.capture(pid: process.pid, window: commandWindow) else { return nil }
                return { owner.commandOrder = order }
            }, check: {
                try check()
                try target.validate(input: true)
            },
            checkObservation: {
                try RequestDiagnostics.checkCancellation()
                guard NativeProcessIdentity.read(application.processIdentifier) == process else {
                    throw DriverError(
                        "the original action host changed during local activity observation", code: .staleTarget)
                }
            }, onPreparation: onPreparation, onNativePreparation: { event in
                NativeForegroundRestorationScope.current?.record(event)
                onNativePreparation(event)
            }, onColdActivation: {
                NativeForegroundResponsibility.current?.observedLocalActivation(of: process)
            }, wait: { try await Task.sleep(for: .seconds($0)) })
        }
        if let activationWindow = requirement.window, outcome == .activityObserved {
            coordinator.observedActivity(process, window: activationWindow)
        }
        if requirement == .activeWhenKnownInactive, outcome == .activityObserved {
            // Returning the real foreground is an actual state boundary. Do not
            // reuse an active sample that preceded a required restitution.
            try check()
            try target.validate(input: true)
            if AXAccess.read(root, kAXFrontmostAttribute).value as? Bool == false { return .posted }
        }
        return outcome
    }

    /// Optional construction and provider observations never authorize a new
    /// foreground route or prove input readiness.
    static func prepare(
        pid: pid_t, requirement: Requirement = .optional,
        sample: () throws -> State, sampleWindowActivity: ((TimeInterval) throws -> State)? = nil, alreadyPosted: (Bool?) -> Bool,
        beforeInactivePost: (@MainActor (pid_t) throws -> Bool)? = nil,
        waitForKeyboardGap: () async throws -> Void = {}, allowObjectPost: () throws -> Bool = { true },
        addressedWindow: () -> CGWindowID? = { nil }, make: (CGWindowID?) -> CGEvent?,
        post: (CGEvent, CGWindowID?) -> Void, captureOrder: (() -> (() -> Void)?)? = nil,
        check: () throws -> Void, checkObservation: (() throws -> Void)? = nil,
        onPreparation: (String) -> Void, onNativePreparation: (NativePreparationEffect) -> Void,
        onColdActivation: () -> Void = {}, uptime: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        wait: (TimeInterval) async throws -> Void
    ) async throws -> Outcome {
        func finish(_ outcome: Outcome) throws -> Outcome {
            try check()
            return outcome
        }
        // The instance adapter has already checked this scope at entry. Its
        // optional read needs only a live process and cancellation check here.
        // Both the first possible effect and every exit still use the full check.
        if requirement == .optional, let checkObservation { try checkObservation() }
        else { try check() }
        let initial = try sample()
        // Optional activity synchronously skips, constructs an event or
        // reports unavailability. Each exit and the actual post have a live
        // scope check below. Avoid collecting all windows twice in between.
        if requirement == .optional { try RequestDiagnostics.checkCancellation() }
        else { try check() }
        switch requirement {
        case .activeWhenKnownInactive:
            if initial.reportedActive == true { return try finish(.activityObserved) }
            if initial.reportedActive == nil { return try finish(.skipped) }
        case .pointerActivity:
            // This click already has an addressed transport. A live inactive
            // report qualifies its optional preparation; no key handoff follows.
            guard let front = initial.foregroundPID, front != pid else { return try finish(.skipped) }
            if initial.reportedActive == true { return try finish(.activityObserved) }
            guard initial.reportedActive == false else { return try finish(.skipped) }
        case .windowActivation:
            guard let front = initial.foregroundPID, front != pid else { return try finish(.skipped) }
            // Resume the pending title step for this exact window. Activity in
            // another window alone cannot establish a new window preparation.
            if initial.reportedActive == true && alreadyPosted(initial.reportedActive) { return try finish(.activityObserved) }
        case .optional:
            guard let front = initial.foregroundPID, front != pid, initial.reportedActive != true else {
                return try finish(.skipped)
            }
            if initial.reportedActive == nil && alreadyPosted(initial.reportedActive) { return try finish(.skipped) }
        case .objectWrite:
            guard let front = initial.foregroundPID, front != pid else { return try finish(.skipped) }
            if initial.reportedActive == true && !initial.needsProcessPost { return try finish(.activityObserved) }
            if alreadyPosted(initial.reportedActive) { return try finish(.skipped) }
        }
        if requirement == .objectWrite {
            try await waitForKeyboardGap()
            try check()
        }
        let window = requirement.window ?? (initial.needsProcessPost ? nil : addressedWindow())
        guard let event = make(window) else { return try finish(.unavailable) }
        try check()
        // The window-local AXRaise, when qualified, precedes the process
        // notification and can already change the user's stack on its own.
        var armOrder = window == nil ? captureOrder?() : nil
        if armOrder != nil { try check() }
        if requirement == .optional, window == nil, initial.reportedActive == false, let front = initial.foregroundPID,
            try beforeInactivePost?(front) == true
        {
            armOrder?()
            armOrder = nil
            try check()
            let updated = try sample()
            if updated.reportedActive == true { return try finish(.activityObserved) }
            guard updated.foregroundPID == front else { return try finish(.skipped) }
            try check()
            event.timestamp = DispatchTime.now().uptimeNanoseconds
        }
        if requirement == .objectWrite {
            guard try allowObjectPost() else { return try finish(.skipped) }
            event.timestamp = DispatchTime.now().uptimeNanoseconds
        }
        let detail = "process-local application activation notification"
        onPreparation(detail)
        onNativePreparation(.init(kind: .focusNotification, phase: .willSend, detail: detail, window: window))
        post(event, window)
        armOrder?()
        onNativePreparation(.init(kind: .focusNotification, phase: .returned, detail: detail, window: window))
        let inactive = initial.reportedActive == false
        func observedPost() throws -> Outcome {
            let result = try finish(.activityObserved)
            // An already active window can also need a notification.
            // Only a confirmed cold transition starts a new settling interval.
            if inactive { onColdActivation() }
            return result
        }
        let coldWrite = inactive && requirement.independentlyAddressed
        if requirement == .objectWrite && !coldWrite { return try finish(.posted) }
        let start = uptime(), requestDeadline = RequestDiagnostics.deadline ?? .infinity
        let available = requestDeadline - start
        let extended = inactive && available >= 0.30 + minimumWriteBudget
        if window != nil || coldWrite || extended {
            // A responsive AX server can accept a press before AppKit has
            // processed the activation, including a process-wide one. Observe
            // this one submission without making a reply an input condition.
            // Only a live, explicitly inactive receiver can justify a longer
            // wait. Spend at most a fifth of a long request and back off reads.
            // A blocked AX server gets a short opportunity to recover instead.
            let interval = extended ? min(6, max(0.30, available / 5)) : 0.12
            let reserve = requirement.independentlyAddressed ? minimumWriteBudget : 0
            let limit = min(start + interval, requestDeadline - reserve)
            var deadline = limit
            var pause = 0.005
            var observations = 0
            var observed = false
            defer {
                if inactive {
                    diagnose(["kind": "object_activity", "phase": "afterPost", "targetPID": pid,
                              "observedActive": observed, "observations": observations,
                              "elapsedMs": (uptime() - start) * 1000])
                }
            }
            for _ in 0..<64 {
                try checkObservation?()
                let remaining = deadline - uptime()
                guard remaining > 0 else { break }
                let current = try sampleWindowActivity?(remaining) ?? sample()
                observations += 1
                try checkObservation?()
                let now = uptime()
                guard now <= deadline else { break }
                if coldWrite && current.foregroundPID != initial.foregroundPID { break }
                if current.reportedActive == true {
                    observed = true
                    return try observedPost()
                }
                if current.foregroundPID == pid { return try finish(.posted) }
                guard current.reportedActive == false || current.activityPending else { break }
                deadline = current.activityPending ? min(limit, start + 0.8) : limit
                guard deadline - now >= 0.005 else { break }
                if now - start >= 0.1 { pause = min(0.15, pause * 2) }
                try await wait(min(pause, deadline - now))
            }
            return try finish(.posted)
        }
        // At most two queue turns under the original budget. Ordinary optional
        // context never becomes a readiness gate; a proven inactive Qt opener
        // separately consumes the observed outcome before dispatch.
        for attempt in 0..<3 {
            try checkObservation?()
            let current = try sample()
            try checkObservation?()
            if current.reportedActive == true { return try observedPost() }
            // A missing provider report cannot turn optional context into a gate.
            if current.reportedActive == nil || requirement == .optional && current.foregroundPID == pid {
                return try finish(.posted)
            }
            if attempt < 2 { try await wait(0.005) }
        }
        return try finish(.posted)
    }
}
