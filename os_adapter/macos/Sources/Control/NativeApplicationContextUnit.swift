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
    }
    let application: NSRunningApplication
    var commandWindow: CGWindowID?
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

    /// Missing provider activity must not cause repeated submissions. A
    /// focused-window receipt alone cannot contradict a fresh inactive report.
    static func reusePost(_ form: NativeActivationPost?, active: Bool?) -> Bool {
        form == .process || (form == .focusedWindow && active == nil)
    }

    private static let minimumWriteBudget: TimeInterval = 0.15
    private static let keyboardQuietPeriod: TimeInterval = 0.15
    static var keyboardIdle: TimeInterval {
        min(CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: .keyDown),
            CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: .keyUp))
    }

    static func keyboardGapWait(idle: TimeInterval, remaining: TimeInterval) -> TimeInterval? {
        let gap = keyboardQuietPeriod - idle
        return gap > 0 && remaining - gap > minimumWriteBudget ? gap : nil
    }

    /// An independently addressed write can proceed when optional local activity
    /// is unavailable. The selected mechanism still checks its original receiver.
    @discardableResult static func prepareObjectWrite(
        _ unit: (any NativeApplicationContextInput)?, op: NativeOperation, receipt: NativeExecutionReceipt,
        requirement: Requirement = .objectWrite
    ) async throws -> Outcome? {
        let remaining = min(op.deadline, RequestDiagnostics.deadline ?? .infinity) - ProcessInfo.processInfo.systemUptime
        guard let unit, remaining > minimumWriteBudget,
              NativeForegroundResponsibility.current?.retainedPresentation == nil else { return nil }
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
        } catch let error as ClassifiedFailure
            where [.inputUnavailable, .observationIncomplete, .staleTarget, .permissionRequired, .unsupportedOperation]
                .contains(error.code) {
            // Failure of this borrowed host is local to preparation. Cancellation,
            // a real interruption and unconfirmed handback retain their semantics.
            if let effect = (error as? DriverError)?.effect, effect != .none { throw error }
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
            guard !target.isForeground, prior != .process else { return .skipped }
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
                let active = AXAccess.read(root, kAXFrontmostAttribute).value as? Bool
                inactiveEpoch = front != nil && front != process.pid && active == false ? epoch : nil
                // A window notification alone can publish AXFrontmost before content accepts a first click.
                // A completed title preparation can be reused while its original window is still key.
                let needsProcessPost = prior == .window && active == true && !originalKeyWindowStillPrepared()
                    && !Self.presentedPopup(commandWindow, pid: process.pid)
                return State(foregroundPID: front, reportedActive: active, needsProcessPost: needsProcessPost)
            }, sampleWindowActivity: { remaining in
                let foregroundPID = NSWorkspace.shared.frontmostApplication?.processIdentifier
                guard AXUIElementSetMessagingTimeout(root, Float(min(remaining, 0.1))) == .success else {
                    return State(foregroundPID: foregroundPID)
                }
                let activity = AXAccess.read(root, kAXFrontmostAttribute)
                let pending: Bool
                if case .unavailable(.noValue) = activity { pending = true } else { pending = false }
                return State(foregroundPID: foregroundPID, reportedActive: activity.value as? Bool, activityPending: pending)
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
            addressedWindow: {
                Self.activationWindow(requirement, commandWindow: commandWindow) {
                    AXAccess.element(root, kAXFocusedWindowAttribute).flatMap { BackgroundEvents.nativeWindowID($0) }
                }
            },
            make: { activationWindow in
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
                    pid: application.processIdentifier, window: activationWindow, event: event, stage: .preparation,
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
            },
            wait: { try await Task.sleep(for: .milliseconds(5)) })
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
        uptime: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        wait: () async throws -> Void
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
        if requirement == .objectWrite { return try finish(.posted) }
        if window != nil {
            // A window-addressed notification can take about 100 ms to
            // publish local AXFrontmost. This is one notification, observed
            // under the original request deadline and process fence.
            let deadline = min(uptime() + 0.12, RequestDiagnostics.deadline ?? .infinity)
            while true {
                try checkObservation?()
                let remaining = deadline - uptime()
                guard remaining > 0 else { break }
                let current = try sampleWindowActivity?(remaining) ?? sample()
                try checkObservation?()
                guard uptime() <= deadline else { break }
                if current.reportedActive == true { return try finish(.activityObserved) }
                if current.foregroundPID == pid { return try finish(.posted) }
                guard current.reportedActive == false || current.activityPending, deadline - uptime() >= 0.005 else { break }
                try await wait()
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
            if current.reportedActive == true { return try finish(.activityObserved) }
            // A missing provider report cannot turn optional context into a gate.
            if current.reportedActive == nil || requirement == .optional && current.foregroundPID == pid {
                return try finish(.posted)
            }
            if attempt < 2 { try await wait() }
        }
        return try finish(.posted)
    }
}
