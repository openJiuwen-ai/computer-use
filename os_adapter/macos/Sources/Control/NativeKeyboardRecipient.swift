// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A call-local event endpoint and its independent focused-object/window proof.
/// Every new event rechecks the retained proof; cleanup keeps the captured PID.
@MainActor struct NativeKeyboardRecipient {
    typealias Endpoint = NativeEventEndpoint.Candidate<AXUIElement>
    enum FocusReport {
        case element(AXUIElement), absent, unavailable

        var value: AXUIElement? {
            if case .element(let element) = self { return element }
            return nil
        }
    }
    /// Read-only OS leaves used by resolution and the final dispatch proof.
    @MainActor struct Queries {
        var focusReport: @MainActor (pid_t) -> FocusReport = {
            switch AXAccess.read(AXUIElementCreateApplication($0), kAXFocusedUIElementAttribute) {
            case .value(let value) where CFGetTypeID(value) == AXUIElementGetTypeID():
                return .element(unsafeDowncast(value, to: AXUIElement.self))
            case .unsupported, .unavailable(.noValue): return .absent
            default: return .unavailable
            }
        }
        func focus(_ pid: pid_t) -> AXUIElement? { focusReport(pid).value }
        var foregroundPID: @MainActor () -> pid_t? = { NSWorkspace.shared.frontmostApplication?.processIdentifier }
        var focusedWindow: @MainActor (pid_t) -> AXUIElement? = {
            AXAccess.element(AXUIElementCreateApplication($0), kAXFocusedWindowAttribute)
        }
        var fieldWindow: @MainActor (AXUIElement) -> AXUIElement? = { AXAccess.element($0, kAXWindowAttribute) }
        var fieldFocused: @MainActor (AXUIElement) -> Bool? = {
            AXAccess.read($0, kAXFocusedAttribute).value as? Bool
        }
        var matchesRelation: @MainActor (NativeReceiverRelation, AXUIElement, AXUIElement, pid_t) throws -> Bool = {
            try $0.matches(focused: $1, window: $2, pid: $3)
        }
        var matchesAutocompleteCaret: @MainActor (AXUIElement, AXUIElement, AXUIElement, pid_t) throws -> Bool =
            NativeReceiverRelation.matchesAutocompleteCaret
        var ownsVirtualFocus: @MainActor (AXUIElement, AXUIElement, AXUIElement, Bool) throws -> Bool = {
            try NativeReceiverRelation.ownsVirtualFocus(editor: $0, focused: $1, window: $2, literalInsertion: $3)
        }
        var actualPID: @MainActor (AXUIElement) -> pid_t? = BackgroundEvents.accessibilityProcessID
        var belongs: @MainActor (AXUIElement, WindowGeometry.WindowMapping) -> Bool = { element, window in
            WindowGeometry.owningWindow(element, pid: window.pid, within: window).map {
                WindowGeometry.matches($0, window)
            } == true
        }
        var process: @MainActor (pid_t) -> NativeProcessIdentity? = NativeProcessIdentity.read
        var windowID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
        var role: @MainActor (AXUIElement) -> String? = { AXAccess.read($0, kAXRoleAttribute).value as? String }
        var endpoint: @MainActor (AXUIElement) throws -> Endpoint? = NativeEventEndpoint.read
        var webArea: @MainActor (AXUIElement, WindowGeometry.WindowMapping, pid_t) -> AXUIElement? = {
            BackgroundEvents.hostedWebArea($0, in: $1, actual: $2)
        }
    }
    struct Scope {
        let window: WindowGeometry.WindowMapping
        let process: NativeProcessIdentity
    }

    enum RemoteRoute {
        case hostedWeb(AXUIElement, Scope)
        case ordinaryApplication(Scope)
        case viewService(Scope)

        var scope: Scope {
            switch self {
            case .hostedWeb(_, let scope), .ordinaryApplication(let scope), .viewService(let scope): return scope
            }
        }
    }

    let pid: pid_t
    let window: CGWindowID?
    let remoteElement: AXUIElement?
    let presenter: pid_t
    /// Actual owner of the focused AX object, independently of the event PID.
    let process: NativeProcessIdentity?
    let axWindow: CGWindowID?
    let remoteRoute: RemoteRoute?
    let endpoint: Endpoint?
    let endpointProcess: NativeProcessIdentity?
    struct LocalFocus {
        let element: AXUIElement
        let window: AXUIElement
        var relation: NativeReceiverRelation? = nil
        var addressedEditor = false
        var literalInsertion = false
        var autocompleteSuggestion: AXUIElement? = nil
    }
    /// A compound input may legally change responders. Bind the final endpoint check
    /// to the receiver proved by the semantic check for this down, including an
    /// independently focused element when the application's focus attribute is absent.
    @MainActor final class DispatchFocus {
        private(set) var expected: LocalFocus?

        func updateAutocomplete(editor: AXUIElement, suggestion: AXUIElement, window: AXUIElement) {
            expected = .init(element: editor, window: window, autocompleteSuggestion: suggestion)
        }

        func update(_ state: NativeReceiverSnapshot, addressed: AXUIElement?, relation: NativeReceiverRelation? = nil,
                    continuity: NativeReceiverContinuity? = nil) {
            expected = nil
            // A window-only route with no original control keeps its visual input
            // contract even if AX starts reporting an intermittent descendant.
            guard continuity?.hasConcreteReceiver != false, let window = state.window else { return }
            if let relation, case .virtualFocus = relation.selection,
                state.relatedEditor.map({ CFEqual($0, relation.editor) }) == true {
                expected = .init(element: relation.editor, window: window, relation: relation)
                return
            }
            let reported = state.focus ?? (state.relatedEditor == nil ? nil : state.reportedFocus)
            guard let receiver = reported ?? (state.focusReportAbsent ? addressed : nil),
                !CFEqual(receiver, window), !CFEqual(receiver, state.surface ?? window) else { return }
            expected = .init(element: receiver, window: window,
                             addressedEditor: addressed.map { CFEqual($0, receiver) } == true)
        }
    }
    /// Retained only by a qualified local editor route with an exact receiver.
    var expectedLocalFocus: LocalFocus? = nil
    var layoutText: Input.LayoutText? = nil
    var requiresForegroundTextClient = false
    var editingHostReady: (@MainActor () throws -> Bool)? = nil
    var dispatchFocus: DispatchFocus? = nil
    var localKeyboardWindow: WindowGeometry.WindowMapping? = nil
    var presentedMenu: NativePresentedMenu.Proof? = nil

    static func resolve(_ window: WindowGeometry.WindowMapping) throws -> Self {
        try resolve(window, using: Queries())
    }

    static func resolve(_ window: WindowGeometry.WindowMapping, using query: Queries) throws -> Self {
        guard let focus = query.focus(window.pid) else {
            return local(window)
        }
        guard let actual = query.actualPID(focus) else {
            throw DriverError(
                "native keyboard recipient is unavailable; no requested input sent", code: .inputUnavailable)
        }
        if actual == window.pid {
            let recipient = local(window)
            try recipient.validateLocalWindow(focus, using: query, failure: .inputUnavailable)
            return recipient
        }
        // AX proxies can advertise a service PID while their proven owning
        // window is the presenter's panel. PID equality is not containment.
        guard query.belongs(focus, window), let host = query.process(window.pid),
            let process = query.process(actual)
        else {
            throw DriverError(
                "the focused input has no confirmed event recipient in the selected window; no requested input sent",
                code: .inputUnavailable)
        }
        let scope = Scope(window: window, process: host)
        let serviceWindow = query.windowID(focus)
        let route: RemoteRoute
        let recipient: pid_t
        let eventWindow: CGWindowID?
        let endpoint: Endpoint?
        let endpointProcess: NativeProcessIdentity?
        if let area = query.webArea(focus, window, actual),
            KeyboardEventRoute.resolve(
                hostWindow: window.id, focusWindow: serviceWindow,
                webAreaWindow: query.windowID(area), hasHostedWebArea: true) == .host
        {
            route = .hostedWeb(area, scope)
            recipient = window.pid
            eventWindow = window.id
            endpoint = nil
            endpointProcess = nil
        } else {
            guard let resolved = try query.endpoint(focus),
                let process = query.process(resolved.pid)
            else {
                throw DriverError(
                    "native event endpoint is unavailable; no requested input sent", code: .inputUnavailable)
            }
            endpoint = resolved
            endpointProcess = process
            if resolved.kind == .ordinaryApplication {
                // Ordinary applications receive host-forwarded AppKit events;
                // their independent AX window is not an event destination proof.
                route = .ordinaryApplication(scope)
                recipient = window.pid
                eventWindow = window.id
            } else {
                route = .viewService(scope)
                recipient = resolved.pid
                // A skipped non-event process must not lend its window to the
                // service endpoint. An absent service ID uses its focused responder.
                eventWindow = query.windowID(resolved.element)
            }
        }
        let result = Self(
            pid: recipient, window: eventWindow, remoteElement: focus, presenter: window.pid,
            process: process, axWindow: serviceWindow, remoteRoute: route,
            endpoint: endpoint, endpointProcess: endpointProcess)
        try result.validateFocus(using: query)
        var reported: pid_t = 0
        let reportedStatus = WindowGeometry.inputDiagnosticsEnabled ? AXUIElementGetPid(focus, &reported) : .failure
        diagnose(
            [
                "kind": "keyboard_recipient_resolution", "presenterPID": window.pid,
                "reportedPID": reportedStatus == .success ? reported as Any : NSNull(),
                "accessibilityPID": actual, "endpointPID": endpoint?.pid as Any? ?? NSNull(),
                "recipientPID": recipient, "hostWindow": window.id,
                "eventWindow": eventWindow as Any? ?? NSNull(),
            ] as [String: Any])
        return result
    }

    private static func local(_ window: WindowGeometry.WindowMapping) -> Self {
        Self(
            pid: window.pid, window: window.id, remoteElement: nil, presenter: window.pid,
            process: nil, axWindow: nil, remoteRoute: nil, endpoint: nil, endpointProcess: nil,
            localKeyboardWindow: window)
    }

    func validate() throws {
        try validate(using: Queries())
    }

    func validate(using query: Queries) throws {
        guard let focus = remoteElement else { return }
        guard let process, query.process(process.pid) == process,
            query.actualPID(focus) == process.pid,
            axWindow == nil || query.windowID(focus) == axWindow,
            query.role(focus) != nil,
            let route = remoteRoute, query.process(presenter) == route.scope.process,
            query.belongs(focus, route.scope.window)
        else {
            throw DriverError(
                "embedded input recipient or window changed; remaining input was not sent", code: .staleTarget)
        }
        if case .hostedWeb(let area, let scope) = route {
            guard let currentArea = query.webArea(focus, scope.window, process.pid),
                CFEqual(currentArea, area),
                KeyboardEventRoute.resolve(
                    hostWindow: scope.window.id, focusWindow: query.windowID(focus),
                    webAreaWindow: query.windowID(currentArea), hasHostedWebArea: true) == .host
            else {
                throw DriverError("embedded web input route changed; remaining input was not sent", code: .staleTarget)
            }
        } else {
            guard let endpoint, let endpointProcess, query.process(endpointProcess.pid) == endpointProcess,
                let current = try query.endpoint(focus), current.pid == endpoint.pid,
                current.kind == endpoint.kind, CFEqual(current.element, endpoint.element)
            else {
                throw DriverError("native event endpoint changed; remaining input was not sent", code: .staleTarget)
            }
        }
    }

    /// A process-addressed event can be consumed by a sibling window. A reported
    /// different window disqualifies the receiver unless its attached surface
    /// is independently owned by our keyboard window. Missing IDs are handled by
    /// the ordinary window/receiver checks, not treated as contradictions.
    private func validateLocalWindow(_ focus: AXUIElement, using query: Queries, failure: FailureCode) throws {
        if let window = localKeyboardWindow, let actual = query.windowID(focus),
            actual != window.id, !query.belongs(focus, window)
        {
            throw DriverError("the focused input belongs to a different keyboard window", code: failure)
        }
    }

    @discardableResult
    func validateFocus() throws -> AXUIElement? {
        try validateFocus(using: Queries())
    }

    /// Menus and remote routes own separate proofs. Only local validation can
    /// yield a concrete local focus for the caller's dispatch receipt.
    @discardableResult
    func validateFocus(using query: Queries) throws -> AXUIElement? {
        let metric = RequestDiagnostics.metrics?.start(.recipientValidation)
        defer { metric?.end() }
        if let presentedMenu {
            // Menu tracking owns the key independently of the document's reported responder.
            // A successful down can close the popup; paired release keeps the captured PID/WID.
            guard NativePresentedMenu.current(pid: presenter) == presentedMenu else {
                throw DriverError("the selected native menu changed before the key press", code: .staleTarget)
            }
            return nil
        }
        try validate(using: query)
        if let remoteElement {
            guard let current = query.focus(presenter), CFEqual(current, remoteElement) else {
                throw DriverError("embedded input focus changed; remaining input was not sent", code: .staleTarget)
            }
            return nil
        }
        // Marker and editing-host queries can service pending focus changes in
        // the provider. Confirm the actual responder after those queries.
        if let editingHostReady, try !editingHostReady() {
            throw NativeRouteUnavailable(description: "the original field does not own the document's text input client")
        }
        let dispatchExpected = dispatchFocus?.expected
        let expectedFocus = dispatchExpected?.autocompleteSuggestion != nil
            ? dispatchExpected : expectedLocalFocus ?? dispatchExpected
        if let expected = expectedFocus {
            let editor = try validateExpectedFocus(expected, using: query)
            guard !requiresForegroundTextClient || query.foregroundPID() == presenter else {
                throw DriverError("the foreground text client changed before the addressed key", code: .inputUnavailable)
            }
            return editor
        }
        guard let current = query.focus(presenter) else { return nil }
        guard query.actualPID(current) == pid else {
            throw DriverError("keyboard recipient process changed; remaining input was not sent", code: .staleTarget)
        }
        try validateLocalWindow(current, using: query, failure: .staleTarget)
        return current
    }

    private func validateExpectedFocus(_ expected: LocalFocus, using query: Queries) throws -> AXUIElement {
        let editor = expected.element, owningWindow = expected.window
        let lost = DriverError("the original local keyboard receiver lost focus; remaining input was not sent",
                               code: .staleTarget)
        guard pid == presenter, let original = localKeyboardWindow, original.id == window, original.pid == presenter,
            let editorPID = query.actualPID(editor) else { throw lost }
        if editorPID != pid {
            // A hosted WebView receives keys in the host window, while its addressed
            // accessibility editor can live in the renderer. Prove this exact route
            // before rechecking the current field focus below.
            guard expected.addressedEditor, query.belongs(editor, original),
                let area = query.webArea(editor, original, editorPID),
                KeyboardEventRoute.resolve(hostWindow: original.id, focusWindow: query.windowID(editor),
                                           webAreaWindow: query.windowID(area), hasHostedWebArea: true) == .host
            else { throw lost }
        }
        // AX window/containment lookups can re-enter the provider and change focus.
        // Check those first so the last report before an ordinary down is the responder.
        try validateLocalWindow(editor, using: query, failure: .staleTarget)
        let report = query.focusReport(presenter)
        if let current = report.value, CFEqual(current, editor) { return editor }

        if case .element = report, expected.relation == nil, expected.autocompleteSuggestion == nil,
            expectedLocalFocus == nil { throw lost }
        guard query.fieldWindow(editor).map({ CFEqual($0, owningWindow) }) == true,
            query.windowID(owningWindow).map({ $0 == original.id }) != false else { throw lost }
        let sameFocusedWindow = query.focusedWindow(presenter).map { CFEqual($0, owningWindow) }
        switch report {
        case .element(let focused):
            guard sameFocusedWindow != false, query.actualPID(focused) == pid else { throw lost }
            if let suggestion = expected.autocompleteSuggestion {
                guard sameFocusedWindow == true, CFEqual(suggestion, focused),
                    try query.matchesAutocompleteCaret(editor, focused, owningWindow, pid) else { throw lost }
            } else if let relation = expected.relation {
                guard case .virtualFocus = relation.selection, CFEqual(relation.editor, editor),
                    try query.matchesRelation(relation, focused, owningWindow, pid) else { throw lost }
            } else {
                // The first character can open the retained text editor's own suggestion list.
                guard try query.ownsVirtualFocus(editor, focused, owningWindow, expected.literalInsertion) else { throw lost }
            }
            try validateLocalWindow(focused, using: query, failure: .staleTarget)
            guard let final = query.focus(presenter), CFEqual(final, focused) || CFEqual(final, editor) else { throw lost }
        case .absent:
            guard sameFocusedWindow == true, query.fieldFocused(editor) == true else { throw lost }
            // The provider can start reporting another field during the independent checks.
            switch query.focusReport(presenter) {
            case .absent: break
            case .element(let final) where CFEqual(final, editor): break
            default: throw lost
            }
        case .unavailable: throw lost
        }
        return editor
    }
}
