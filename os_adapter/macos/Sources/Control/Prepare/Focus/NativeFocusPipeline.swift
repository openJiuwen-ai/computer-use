// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Establish process/window input context inside the selected native operation.
@MainActor enum NativeFocusPipeline {
    enum TitlePreparation {
        case unavailable, prepared, foregroundRestored

        var keyWindowPrepared: Bool {
            get throws {
                switch self {
                case .prepared: return true
                case .unavailable: return false
                case .foregroundRestored:
                    throw NativePreparationUnavailable(description: "the prepared key context is unconfirmed after foreground restoration")
                }
            }
        }
    }

    static func passiveTitlePress(
        at point: CGPoint, window: WindowGeometry.WindowMapping, source: CGEventSource
    ) throws -> NativePointerEvents {
        // AX already resolved the title to a signed Quartz screen point.
        let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: [:],
                                             foreground: false, element: true)
        return try NativePointerEvents(request: intent, from: point, to: nil, viewport: window.frame.size,
                                       source: source, windowID: window.id, positionBeforeGesture: false)
    }

    static func canPrepareColdTitle(
        window: WindowGeometry.WindowMapping, pointerAvailable: Bool = BackgroundEvents.capabilities.windowDirectedTransport,
        validateOwner: @MainActor (WindowGeometry.WindowMapping) throws -> Void = BackgroundEvents.requireWindowOwner
    ) throws -> Bool {
        // The subsequent title press needs a window-local mouse address even
        // when the independent application notification is available.
        guard pointerAvailable else { return false }
        try validateOwner(window)
        return true
    }

    /// A standard window can take its local key state through its verified title.
    /// When a sibling already owns the local key state, no activation is needed.
    static func prepareKeyboardTitle(
        _ target: BackgroundTarget, window: WindowGeometry.WindowMapping, element: AXUIElement,
        previousKeyWindow: NativeKeyboardTitleActivation.PreviousKey?, contentPoint: CGPoint? = nil,
        check: @escaping @MainActor () throws -> Void,
        onPreparation: @escaping @MainActor (String) -> Void,
        onNonRepeatablePreparation: @escaping @MainActor (String) -> Void,
        onCleanupUnknown: @escaping @MainActor () -> Void,
        onNativePreparation: @escaping @MainActor (NativePreparationEffect) -> Void = { _ in },
        confirmKeyWindow: (() async throws -> Void)? = nil
    ) async throws -> TitlePreparation {
        func titlePoint(_ mapping: WindowGeometry.WindowMapping) throws -> CGPoint? {
            let point = contentPoint.map {
                CGPoint(x: $0.x + mapping.frame.minX - window.frame.minX, y: $0.y + mapping.frame.minY - window.frame.minY)
            }
            if case .noKeyWindow = previousKeyWindow {
                guard let point, !target.isForeground else { return nil }
                return try NativeKeyboardTitleActivation.keylessPoint(element: element, window: mapping, contentPoint: point)
            }
            return try NativeKeyboardTitleActivation.point(
                element: element, window: mapping, coveringWindow: previousKeyWindow?.id, contentPoint: point)
        }
        func reportedKeyWindow() throws -> CGWindowID? {
            switch previousKeyWindow {
            case .pointerWindow, .noKeyWindow:
                return NativeKeyboardTitleActivation.reportedPointerWindow(
                    AXUIElementCreateApplication(window.pid), original: element, mapping: window)
            default: break
            }
            let state = try NativeReceiverSnapshot.read(application: target.application, window: element)
            let local = state.localKeyWindowID(pid: window.pid)
            guard case .hosted(let previous) = previousKeyWindow else { return local }
            if let local { return local == previous.window.id ? nil : local }
            return try previous.matches(state) ? previous.window.id : nil
        }
        guard let process = target.capturedProcessIdentity, try titlePoint(window) != nil
        else { return .unavailable }
        let source = try Input.source()
        return try await NativeForegroundRestorationScope.perform(
            target: target, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown
        ) {
            try check()
            let coordinator = SyntheticFocusCoordinator.shared
            if let previousKeyWindow {
                let keyWindow = try reportedKeyWindow()
                if keyWindow == window.id { return .prepared }
                guard keyWindow == previousKeyWindow.id else { return .unavailable }
                try BackgroundEvents.requirePointerRoute(window: window)
            } else {
                guard try canPrepareColdTitle(window: window) else { return .unavailable }
                var notificationPosted = false
                let activity = try await NativeApplicationContextUnit(application: target.application).prepare(
                    requirement: .windowActivation(window.id), check: check, onPreparation: onNonRepeatablePreparation,
                    onCleanupUnknown: onCleanupUnknown, onNativePreparation: { effect in
                        onNativePreparation(effect)
                        if effect.phase == .returned {
                            notificationPosted = true
                            coordinator.awaitTitleActivation(process: process, window: window.id)
                        }
                    })
                guard notificationPosted || coordinator.isAwaitingTitleActivation(target, window: window.id)
                else { return .unavailable }
                guard activity == .activityObserved else {
                    throw NativePreparationUnavailable(
                        description: "the original window's local activation is unconfirmed",
                        windowActivationNotificationOnly: true)
                }
            }
            let current = try NativeWindowUnit(application: target.application, window: element).mapping()
            guard current.id == window.id, current.pid == window.pid, let point = try titlePoint(current)
            else { throw NativePreparationUnavailable(description: "the original window's passive title changed") }
            let sequence = try passiveTitlePress(at: point, window: current, source: source)
            let detail = "window-directed passive title press"
            try await NativeInputActivity.$stage.withValue(.preparation) {
                try await sequence.deliver(check: { _, _ in
                    try check()
                    if let previousKeyWindow, try reportedKeyWindow() != previousKeyWindow.id {
                        throw NativePreparationUnavailable(description: "the previous key window changed before press")
                    }
                    let live = try NativeWindowUnit(application: target.application, window: element).mapping()
                    guard live.id == current.id, live.pid == current.pid, live.frame == current.frame,
                        try titlePoint(live) == point
                    else { throw NativePreparationUnavailable(description: "the passive title changed before press") }
                    }, post: { event, location in
                        BackgroundEvents.post(event, window: current, point: location)
                        if event.type == .leftMouseUp {
                            onNativePreparation(.init(kind: .passiveTitle, phase: .returned, detail: detail, window: current.id))
                        }
                    },
                    canRelease: { NativeProcessIdentity.read(current.pid) == process }, skipped: onCleanupUnknown,
                    onDispatch: {
                        onNonRepeatablePreparation(detail)
                        // A warm sibling switch posts no activation. The title
                        // itself can trigger one, before the content down.
                        let effect = NativePreparationEffect(
                            kind: .passiveTitle, phase: .willSend, detail: detail, window: current.id)
                        NativeForegroundRestorationScope.current?.record(effect)
                        onNativePreparation(effect)
                    }, onPosted: {})
            }
            if try await NativeForegroundRestorationScope.current?.finish() == true {
                // A pointer must re-hit the original row. A keyboard route
                // can continue if the same window is still the local key
                // window, subject to its normal receiver checks below.
                guard contentPoint == nil, try reportedKeyWindow() == current.id else { return .foregroundRestored }
            }
            try check()
            if let previousKeyWindow {
                var confirmed = false
                for attempt in 0..<4 {
                    try check()
                    let observed = try reportedKeyWindow()
                    if observed == current.id { confirmed = true; break }
                    if let observed, observed != previousKeyWindow.id { break }
                    if attempt < 3 { try await Task.sleep(for: .milliseconds(15)) }
                }
                if !confirmed, case .noKeyWindow = previousKeyWindow { return .unavailable }
                guard confirmed else {
                    throw NativePreparationUnavailable(description: "the selected title press did not confirm the new key window")
                }
            }
            try await confirmKeyWindow?()
            try coordinator.remember(target, window: current, needsKeyWindow: true)
            return .prepared
        }
    }

    @discardableResult static func prepare(
        _ target: BackgroundTarget, window: WindowGeometry.WindowMapping, nativeWindow: AXUIElement? = nil,
        needsKeyWindow: Bool = true, onPreparation: @escaping @MainActor (String) -> Void = { _ in },
        onCleanupUnknown: @escaping @MainActor () -> Void = {},
        beforeAction: @escaping @MainActor () throws -> Void = {},
        onNativePreparation: @escaping @MainActor (NativePreparationEffect) -> Void = { _ in },
        observeOutcome: Bool = false, preparesApplicationActivity: Bool = true, preparesWindowCommand: Bool = false,
        coldCommand: NativeChromiumColdCommand? = nil, planUsingApplicationState: Bool = false
    ) async throws -> NativeFocusOutcome {
        let request = NativeFocusRequest(
            target: target, window: window, element: nativeWindow, needsKeyWindow: needsKeyWindow, check: beforeAction,
            onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown,
            preparesApplicationActivity: preparesApplicationActivity, preparesWindowCommand: preparesWindowCommand,
            onNativePreparation: { event in
                NativeForegroundRestorationScope.current?.record(event)
                onNativePreparation(event)
            })
        let metric = RequestDiagnostics.metrics?.start(.windowPreparation)
        defer { metric?.end() }
        return try await NativeForegroundRestorationScope.perform(
            target: target, onPreparation: onPreparation,
            onCleanupUnknown: onCleanupUnknown
        ) {
          try await run(
            request, observeOutcome: observeOutcome,
            stages: NativeFocusStages(
                begin: {
                    try BackgroundEvents.requireWindowOwner($0.window)
                    SyntheticFocusCoordinator.shared.observe($0.window.pid)
                }, applicationContext: {
                    coldCommand?.discard()
                    try await PrepareFocusApplicationContextPass.run($0)
                }, sample: SampleFocusStatePass.run,
                notify: PrepareSyntheticApplicationPass.run, selectWindow: PrepareTargetWindowPass.run,
                settle: { _ in try await Task.sleep(for: .milliseconds(30)) }, confirm: ConfirmFocusPreparationPass.run,
                prepareColdCommand: { try await coldCommand?.prepare($0) ?? false },
                restoreCommandResponder: NativeChromiumDocumentFocus.restoreCommandResponder,
                finishPreparation: { _ in try await NativeForegroundRestorationScope.current?.finish() ?? false },
                sampleAfterApplicationContext: planUsingApplicationState ? SampleFocusStatePass.applicationState : nil)
          )
        }
    }

    /// The same selected-window composition is used by the native adapter and
    /// mechanism regressions; no injected Plan or second preparation route.
    static func run(_ request: NativeFocusRequest, observeOutcome: Bool, stages: NativeFocusStages) async throws
        -> NativeFocusOutcome
    {
        try stages.begin(request)
        let preparedDocument = try await request.preparesWindowCommand && request.preparesApplicationActivity
            ? stages.prepareColdCommand(request) : false
        var postedActivity = false
        if request.preparesApplicationActivity && !preparedDocument {
            var activity = request
            activity.onNativePreparation = { event in
                if event.kind == .focusNotification, event.phase == .returned { postedActivity = true }
                request.onNativePreparation(event)
            }
            try await stages.applicationContext(activity)
        }
        // The optional context checked this window on exit. The planning read
        // needs the application only. Notifications, selection, any later
        // post-restoration sample and confirmation keep the live window check.
        let state: NativeFocusSnapshot
        if request.preparesApplicationActivity, !request.preparesWindowCommand,
            let sample = stages.sampleAfterApplicationContext
        { state = try sample(request) }
        else { state = try stages.sample(request) }
        if !preparedDocument {
            let plan = PlanFocusPreparationPass.run(state, window: request.window.id, needsKeyWindow: request.needsKeyWindow)
            if plan.notify { try stages.notify(request) }
            if plan.selectWindow { try stages.selectWindow(request) }
            if request.preparesWindowCommand, !state.foreground, state.reportedActive == true,
                state.focusedWindow == request.window.id {
                try stages.restoreCommandResponder(request)
            }
            // A notification's queue settle does not prove receiver readiness.
            if plan.notify || plan.selectWindow { try await stages.settle(request) }
        }
        // Foreground restitution belongs before confirmation/input. Its real
        // deactivation may change the key/main receiver and invalidate receipts.
        let restored = try await stages.finishPreparation(request)
        var restoredState = restored ? try stages.sample(request) : nil
        if request.preparesApplicationActivity, !postedActivity, let state = restoredState,
            !state.foreground && state.reportedActive == false {
            // A selection alone may still need application activity. Repeating
            // an activation just returned to the user can steal focus again.
            try await stages.applicationContext(request)
            restoredState = try stages.sample(request)
        }
        try stages.confirm(request)
        return NativeFocusOutcome(
            initial: state, final: observeOutcome ? try stages.sample(request) : restoredState ?? state,
            waitEnd: .notNeeded)
    }
}
