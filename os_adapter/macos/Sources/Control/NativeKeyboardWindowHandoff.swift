// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Carbon
import ApplicationServices

/// Hold a document selection through keyboard dispatch and return its predecessor.
@MainActor struct NativeKeyboardWindowHandoff {
    let previous: NativeForegroundWindow
    let selected: NativeForegroundWindow
    private let focusSamples: Int

    static func supportsInput(_ kind: NativeKeyboardIntent.Kind) -> Bool {
        kind == .key || kind == .insert
    }

    static func candidate(
        _ unit: NativeKeyboardUnit, kind: NativeKeyboardIntent.Kind, windowScoped: Bool,
        state: NativeKeyboardUnit.State? = nil
    ) throws -> Self? {
        guard supportsInput(kind), windowScoped, unit.windowCommandScope, unit.element == nil,
            unit.receiverRelation == nil, BackgroundTarget(unit.application).isForeground
        else { return nil }
        let current = try state ?? unit.sample()
        guard current.windowRouteBeforeDelivery == "no", current.surface.map({ CFEqual($0, unit.window) }) == true,
            current.window.map({ CFEqual($0, unit.window) }) == true,
            AXAccess.read(unit.window, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole,
            let id = BackgroundEvents.nativeWindowID(unit.window),
            let previous = NativeForegroundWindow.focused(unit.application.processIdentifier),
            let previousID = previous.id, previousID != id, current.reportedFocusWindowID == previousID
        else { return nil }
        guard try NativeReadiness.probeRoute(check: RequestDiagnostics.checkCancellation, probe: {
            try BackgroundEvents.requireKeyboardRoute()
            return true
        }) else { return nil }
        return Self(previous: previous, selected: .init(element: unit.window, id: id), focusSamples: 4)
    }

    static func nativeEditor(
        _ unit: NativeKeyboardUnit, kind: NativeKeyboardIntent.Kind, state: NativeKeyboardUnit.State
    ) throws -> Self? {
        guard kind != .focus, state.windowRoute != "yes", unit.originalAddressedElement || unit.windowCommandScope,
            unit.receiverRelation == nil, unit.cellEditor == nil, let window = state.window, CFEqual(window, unit.window),
            BackgroundTarget(unit.application).isForeground,
            let previous = NativeForegroundWindow.focused(unit.application.processIdentifier),
            let previousID = previous.id, let id = BackgroundEvents.nativeWindowID(window), previousID != id,
            AXAccess.read(previous.element, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole,
            AXAccess.read(window, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole,
            AXAccess.writable(window, kAXMainAttribute).value == true,
            try NativeKeyboardTitleActivation.hasNativeTextTarget(window, pid: unit.application.processIdentifier,
                                                                 matching: unit.element)
        else { return nil }
        return Self(previous: previous, selected: .init(element: window, id: id), focusSamples: 20)
    }

    // A foreground document switch is different from a background post.
    // It temporarily redirects the *user's* next keystroke, even when the
    // directed event carries the correct native window number.
    // The last key can precede operation admission and still belong
    // to the same burst. Observe the same full quiet interval regardless
    // of which side of the call boundary the user typed on.
    private static let quietInterval: TimeInterval = 0.55
    private static let receiverTimeout: TimeInterval = 0.3

    private func previousFocus(_ pid: pid_t) -> AXUIElement? {
        guard let focus = AXAccess.element(AXUIElementCreateApplication(pid), kAXFocusedUIElementAttribute),
            BackgroundEvents.accessibilityProcessID(focus) == pid,
            AXAccess.element(focus, kAXWindowAttribute).map({ CFEqual($0, previous.element) }) == true,
            AXAccess.read(previous.element, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole
        else { return nil }
        return focus
    }

    /// Borrowing the key window can redirect typing in both a document
    /// body and a single-line field. Never read the user's value or range.
    static func recentTypingReceiver(
        idle: TimeInterval, protectedInput: @autoclosure () -> Bool = false,
        focus: () -> AXUIElement?,
        control: @MainActor (AXUIElement) -> NativeKeyboardTextEntry.TypingControl? =
            NativeKeyboardTextEntry.typingControl
    ) -> (element: AXUIElement, control: NativeKeyboardTextEntry.TypingControl)? {
        let recent = idle < quietInterval
        // Secure event input is a system-wide hint. Confirm the actual
        // protected sibling before doing any additional observation.
        guard recent || protectedInput(), let receiver = focus(), let kind = control(receiver),
            recent || kind == .secure
        else { return nil }
        return (receiver, kind)
    }

    // HID and session keyboard clocks can both lag while secure event
    // input is enabled. Time only the latest notice for this exact field
    // during the pending loan. Never inspect a value, key or selection.
    @MainActor fileprivate final class FieldActivity {
        let element: AXUIElement
        let window: AXUIElement
        private(set) var started: TimeInterval = 0
        private var observer: AXObserver?
        private let root: NativeAppObserver.FieldWatch?
        private var directChange: TimeInterval?
        var active: Bool { root?.active != false }
        var changedAt: TimeInterval? { root?.changedAt ?? directChange }

        init(_ element: AXUIElement, window: AXUIElement, pid: pid_t, root: NativeAppObserver.FieldWatch?) {
            self.root = root
            self.element = element
            self.window = window
            defer { started = ProcessInfo.processInfo.systemUptime }
            guard root == nil else { return }
            var observer: AXObserver?
            let status = AXObserverCreate(pid, { _, field, _, context in
                guard let context else { return }
                MainActor.assumeIsolated {
                    let activity = Unmanaged<FieldActivity>.fromOpaque(context).takeUnretainedValue()
                    if CFEqual(field, activity.element) {
                        activity.directChange = ProcessInfo.processInfo.systemUptime
                    }
                }
            }, &observer)
            guard status == .success, let observer,
                AXObserverAddNotification(observer, element, kAXValueChangedNotification as CFString,
                                          Unmanaged.passUnretained(self).toOpaque()) == .success
            else { return }
            self.observer = observer
            CFRunLoopAddSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(observer), .commonModes)
        }

        func stop() {
            guard let observer else { return }
            // Both callbacks and retirement run on the main loop. Remove
            // its only source before disposing of the unretained context.
            CFRunLoopRemoveSource(CFRunLoopGetMain(), AXObserverGetRunLoopSource(observer), .commonModes)
            _ = AXObserverRemoveNotification(observer, element, kAXValueChangedNotification as CFString)
        }
    }

    /// One operation can recheck this handoff. Reuse a live observer
    /// only for the original field in the original user window.
    @MainActor final class PauseBudget {
        fileprivate var unused: TimeInterval?
        private var field: FieldActivity?

        fileprivate func observe(
            _ editor: AXUIElement, window: AXUIElement, owner: NSRunningApplication,
            observeField: NativeAppObserver.ObserveField?
        ) -> FieldActivity? {
            if let field, field.active, CFEqual(field.element, editor), CFEqual(field.window, window) { return field }
            stop()
            field = FieldActivity(editor, window: window, pid: owner.processIdentifier, root: observeField?(owner, editor))
            return field
        }

        func stop() {
            field?.stop()
            field = nil
        }
    }

    static func waitForTypingPause(
        deadline: TimeInterval, budget: PauseBudget = .init(), check: () throws -> Void,
        sameReceiver: () -> Bool = { true },
        observingSince: TimeInterval? = nil, activity: (@MainActor () -> TimeInterval?)? = nil,
        now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime },
        idle: @MainActor () -> TimeInterval = { NativeApplicationContextUnit.keyboardIdle },
        wait: (TimeInterval) async throws -> Void = { try await Task.sleep(for: .seconds($0)) }
    ) async throws {
        // A second check can spend only the unused part of the first
        // wait in addition to its own slice. Preserve the dispatch reserve.
        let started = now()
        let remaining = budget.unused
        budget.unused = 0
        let dispatchBy = deadline - 0.15
        let until = min(dispatchBy, started + 0.75 + (remaining ?? 0))
        // Only a refresh can finish observing the last interval. This also
        // covers a delayed HID report. Charge it once, never per report.
        let settleUntil = remaining == nil ? until : min(dispatchBy, until + quietInterval)
        let protectedSince = observingSince ?? activity.map { _ in started }
        var changedAt: TimeInterval?
        func nextCheck() -> (earliest: TimeInterval, limit: TimeInterval) {
            let elapsed = idle()
            let current = now()
            let key = current - elapsed
            // A final key observed within the shared wait may still
            // settle. The fixed limit never follows additional keys.
            guard let protectedSince else { return (key + quietInterval, settleUntil) }
            if let stamp = activity?() { changedAt = stamp }
            // The protected HID clock publishes bursts about 500 ms late.
            // A matching field callback is precise. Without one covering
            // the latest key, allow one extra interval for the clock lag,
            // even if the provider accepted the subscription.
            if let changedAt, changedAt >= key {
                return (max(protectedSince, changedAt) + quietInterval, until)
            }
            let latest = key + quietInterval
            if current >= protectedSince + quietInterval, key < protectedSince {
                // The only visible packet still predates the watch. Typing
                // may have resumed within the preceding burst's last gap
                // and be waiting for its first report. Cover that gap once,
                // never beyond one additional interval from the watch.
                let gapEnd = min(latest, protectedSince) + quietInterval
                return (max(protectedSince, gapEnd) + quietInterval, settleUntil)
            }
            return (max(protectedSince, latest) + quietInterval, settleUntil)
        }

        while true {
            try check()
            let (earliest, limit) = nextCheck()
            let current = now()
            if earliest <= current {
                let unchanged = sameReceiver()
                try check()
                guard unchanged else {
                    throw NativePreparationUnavailable(description: "the other document's keyboard receiver changed")
                }
                // The receiver check can itself overlap user input.
                if nextCheck().earliest <= now() { return }
                continue
            }
            guard earliest <= limit else {
                if remaining == nil { budget.unused = max(0, until - current) }
                let tooShort = protectedSince.map { $0 + quietInterval > until } ?? false
                throw NativePreparationUnavailable(
                    description: tooShort
                        ? "Too little time to observe the original protected editor before switching windows."
                        : "Recent keyboard activity in another document prevented the window switch.")
            }
            try await wait(max(earliest - current, 0.001))
        }
    }

    func prepare(
        _ unit: NativeKeyboardUnit, in scope: NativeForegroundRestorationScope,
        budget: PauseBudget, observeField: NativeAppObserver.ObserveField?,
        check: () throws -> Void, onPreparation: (String) -> Void
    ) async throws -> NativeKeyboardUnit.State {
        try check()
        let pid = unit.application.processIdentifier
        let idle = NativeApplicationContextUnit.keyboardIdle
        let protectedInput = IsSecureEventInputEnabled()
        if let editor = Self.recentTypingReceiver(
            idle: idle, protectedInput: protectedInput, focus: { previousFocus(pid) }
        ) {
            let activity = protectedInput && editor.control == .secure
                ? budget.observe(editor.element, window: previous.element, owner: unit.application,
                                 observeField: observeField) : nil
            if activity == nil { budget.stop() }
            let observed: (@MainActor () -> TimeInterval?)?
            if let activity { observed = { activity.changedAt } } else { observed = nil }
            // Wait before claiming the original window. Once claimed, the
            // restoration owner detects any new user input or focus change.
            try await Self.waitForTypingPause(
                deadline: RequestDiagnostics.deadline ?? .infinity,
                budget: budget, check: check,
                sameReceiver: {
                    guard activity?.active != false else { return false }
                    let app = AXUIElementCreateApplication(pid)
                    guard let current = AXAccess.element(app, kAXFocusedUIElementAttribute),
                        !CFEqual(current, previous.element) else { return true }
                    return CFEqual(editor.element, current)
                }, observingSince: activity?.started, activity: observed)
        }
        budget.stop()
        try scope.claimLocalWindowSelection(previous: previous, selected: selected)
        let document = NativeDocumentContext(application: unit.application, window: unit.window)
        func checkSelection() throws {
            try check()
            try scope.validateLocalWindowSelection()
        }
        // Selecting the window checks the full target around each
        // mutation. Waiting for its receiver only needs the live loan.
        return try await Self.prepareForDispatch(maxSamples: focusSamples, check: {
            try scope.validateLocalWindowSelection()
        }, select: {
            try document.select(check: checkSelection, onPreparation: onPreparation, onNativePreparation: scope.record)
        }, receiver: {
            let current = try unit.sample()
            guard current.foreground, current.receives(unit.element) else { return nil }
            try scope.validateLocalWindowSelection(requireSelected: true)
            return current
        })
    }

    static func prepareForDispatch<State>(
        maxSamples: Int, check: () throws -> Void, select: () throws -> Void, receiver: () throws -> State?
    ) async throws -> State {
        try check()
        try select()
        let until = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + receiverTimeout)
        for turn in 0..<maxSamples {
            try check()
            if let state = try receiver() { return state }
            guard turn + 1 < maxSamples, ProcessInfo.processInfo.systemUptime < until else { break }
            try await Task.sleep(for: .milliseconds(15))
        }
        throw NativePreparationUnavailable(description: "the selected document did not accept its keyboard input")
    }
}
