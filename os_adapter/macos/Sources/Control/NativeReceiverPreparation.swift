// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Establish AX context on an already selected object. This is preparation,
/// not a declaration that text can be edited or keyboard events delivered.
@MainActor struct NativeReceiverPreparation {
    struct Contract: Equatable { let role: String }
    @MainActor struct WindowQueries {
        var validate: @MainActor (NSRunningApplication) throws -> Void = { try BackgroundTarget($0).validate(input: true) }
        var receiver: @MainActor (AXUIElement, pid_t) throws -> AXUIElement = WindowGeometry.keyboardWindow
    }
    let application: NSRunningApplication
    let window: AXUIElement
    let element: AXUIElement?
    var receiverRelation: NativeReceiverRelation? = nil
    var cellEditor: NativeCellEditorHandoff? = nil

    func contract() -> Contract? {
        guard let element, let role = AXAccess.read(element, kAXRoleAttribute).value as? String, !role.isEmpty,
            AXAccess.writable(element, kAXFocusedAttribute).value == true
        else { return nil }
        return Contract(role: role)
    }

    func readiness() throws -> NativeReadiness {
        let current = try NativeReceiverSnapshot.read(
            application: application, window: window, receiverRelation: receiverRelation)
        let receiver = current.receiver(element)
        if receiver == "yes", let cellEditor,
            try cellEditor.association(window: window).map({ proof in
                element.map { CFEqual($0, proof.editor) } == true
            }) != true
        {
            return NativeReadiness([("receiver", "unknown")], preparationOptions: [.background])
        }
        return NativeReadiness([("receiver", receiver)], preparationOptions: [.background])
    }

    func validate(_ expected: Contract, check: @MainActor () throws -> Void) throws {
        try check()
        guard let element, AXAccess.read(element, kAXRoleAttribute).value as? String == expected.role,
            AXAccess.read(element, kAXEnabledAttribute).value as? Bool != false
        else { throw DriverError("the selected receiver preparation contract changed", code: .inputUnavailable) }
    }

    /// One native focus mutation. The caller supplies fresh scope/ownership
    /// checks; the narrow setter port permits a no-desktop ordering regression.
    static func setFocus(
        _ element: AXUIElement, detail: String, check: () throws -> Void, onPreparation: (String) -> Void,
        onAccepted: (@MainActor (AXUIElement) -> Void)? = nil,
        set: @MainActor (AXUIElement, CFString, CFTypeRef) -> AXError = AXMessaging.setAttributeValue
    ) throws {
        try check()
        onPreparation(detail)
        NativeForegroundRestorationScope.current?.record(
            .init(kind: .receiverFocus, phase: .willSend, detail: detail, window: nil))
        let status = set(element, kAXFocusedAttribute as CFString, kCFBooleanTrue)
        if status == .success {
            onAccepted?(element)
        } else {
            onPreparation("\(detail) returned AXError \(status.rawValue)")
            if status == .invalidUIElement { throw DriverError("receiver disappeared during focus", code: .staleTarget) }
        }
    }

    /// Report whether optional local activity could have changed the receiver.
    typealias BeforeFocus = @MainActor (@escaping @MainActor () throws -> Void) async throws -> Bool

    static func readyBeforeFocus(
        check: @escaping @MainActor () throws -> Void, ready: @MainActor () throws -> Bool,
        beforeFocus: BeforeFocus?
    ) async throws -> Bool {
        if try ready() { return true }
        guard let beforeFocus, try await beforeFocus(check) else { return false }
        try check()
        return try ready()
    }

    /// The caller supplies its route-specific readiness and boundary guard.
    /// Selection editing and keyboard delivery must not share a readiness flag.
    func prepare(
        check: @escaping @MainActor () throws -> Void, ready: @escaping @MainActor () throws -> Bool,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void = {},
        beforeFocus: BeforeFocus? = nil,
        onElementFocused: (@MainActor (AXUIElement) -> Void)? = nil, queries: WindowQueries = WindowQueries()
    ) async throws {
        func checkedWindow() throws -> AXUIElement {
            try check()
            try queries.validate(application)
            try RequestDiagnostics.checkCancellation()
            let current = try queries.receiver(window, application.processIdentifier)
            try RequestDiagnostics.checkCancellation()
            return current
        }
        // One live admission sample precedes the first readiness query. Every
        // effect, optional activity handoff and poll still rechecks its window.
        let keyboardWindow = try checkedWindow()
        func validate() throws {
            guard try CFEqual(checkedWindow(), keyboardWindow) else {
                throw DriverError(
                    "the selected surface changed its keyboard window during preparation", code: .staleTarget)
            }
        }
        func validateEffect() throws {
            try validate()
            try cellEditor?.requireAssociation(element: element, window: window)
        }
        if try await Self.readyBeforeFocus(check: validateEffect, ready: ready, beforeFocus: beforeFocus) { return }
        // An AX focus setter can order the presenter front even when it was
        // already locally active. Capture ownership before that call and
        // settle its effect before confirming the new receiver to the client.
        try await NativeForegroundRestorationScope.perform(
            target: BackgroundTarget(application), onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown
        ) {
            try focus(keyboardWindow, validate: validate, validateEffect: validateEffect,
                      onPreparation: onPreparation, onElementFocused: onElementFocused)
        }
        for attempt in 0..<12 {
            try validate()
            if try ready() { return }
            if attempt < 11 { try await Task.sleep(for: .milliseconds(25)) }
        }
        throw NativePreparationUnavailable(
            description: "native receiver context is not ready; no requested input was sent")
    }

    private func focus(
        _ keyboardWindow: AXUIElement, validate: () throws -> Void, validateEffect: () throws -> Void,
        onPreparation: (String) -> Void, onElementFocused: (@MainActor (AXUIElement) -> Void)?
    ) throws {
        let root = AXUIElementCreateApplication(application.processIdentifier)
        if AXAccess.element(root, kAXFocusedWindowAttribute).map({ CFEqual($0, keyboardWindow) }) != true,
            AXAccess.writable(keyboardWindow, kAXFocusedAttribute).value == true
        {
            try Self.setFocus(
                keyboardWindow, detail: "native window focus", check: validate, onPreparation: onPreparation)
        }
        // AppKit standard documents can expose AXMain as their only writable
        // window selection. An editor focus write alone cannot move between them.
        if AXAccess.read(keyboardWindow, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole {
            let document = NativeDocumentContext(application: application, window: keyboardWindow)
            if try document.focus() == .other {
                try document.select(check: validate, onPreparation: onPreparation) { effect in
                    NativeForegroundRestorationScope.current?.record(effect)
                }
            }
        }
        if let element,
            try NativeReceiverSnapshot.read(
                application: application, window: window, receiverRelation: receiverRelation
            ).receiver(element) != "yes"
        {
            guard AXAccess.writable(element, kAXFocusedAttribute).value == true else {
                throw NativePreparationUnavailable(
                    description: "the selected receiver does not provide direct native focus")
            }
            try Self.setFocus(
                element, detail: "native element focus", check: validateEffect, onPreparation: onPreparation,
                onAccepted: onElementFocused)
        }
    }
}
