// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// Some fields display a value and publish AXPress to open a separate editor.
/// The leaf itself reports disabled for direct entry.
@MainActor enum NativeDisplayField {
    static let clickFamily = "macos.displayFieldPress.v1"

    static func sample(
        _ field: AXUIElement, role: String?, enabled: Bool?, declaredPress: Bool? = nil,
        read: @MainActor (AXUIElement, String) -> AXRead<CFTypeRef> = AXAccess.read,
        writable: @MainActor (AXUIElement, String) -> AXRead<Bool> = AXAccess.writable
    ) throws -> Bool {
        guard role == kAXTextFieldRole, enabled == false else { return false }
        try RequestDiagnostics.checkCancellation()
        guard declaredPress ?? declaresPress(field) else { return false }
        let editable = read(field, "AXEditable").value as? Bool
        guard editable != true else { return false }
        // A declared read-only field may still accept keyboard focus for
        // selection. Without that declaration, require a read-only value
        // and no locally writable focus or text path.
        var readOnlyValue = false
        let keys = editable == false ? [kAXValueAttribute, kAXSelectedTextAttribute]
            : [kAXValueAttribute, kAXSelectedTextAttribute, kAXFocusedAttribute]
        for key in keys {
            switch writable(field, key) {
            case .value(false):
                if key == kAXValueAttribute { readOnlyValue = true }
            case .unsupported: continue
            case .value(true), .invalid, .unavailable: return false
            }
        }
        guard editable == false || readOnlyValue else { return false }
        func relation(_ node: AXUIElement, _ name: String) -> AXUIElement? {
            guard let value = read(node, name).value, CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
            return unsafeDowncast(value, to: AXUIElement.self)
        }

        // Confirm an enabled control owner distinct from the window. A field's
        // placeholder, keyboard focus value and its owner's role do not describe a press.
        guard let owner = relation(field, kAXParentAttribute),
            AXAccess.enabledValue(read(owner, kAXEnabledAttribute).value) == true else { return false }
        let fieldWindow = relation(field, kAXWindowAttribute)
        let deadline = ProcessInfo.processInfo.systemUptime + 0.15
        var current: AXUIElement? = owner
        var visited = Set<AXUIElement>([field])
        while let node = current, ProcessInfo.processInfo.systemUptime < deadline, visited.insert(node).inserted {
            try RequestDiagnostics.checkCancellation()
            if !CFEqual(node, owner), AXAccess.enabledValue(read(node, kAXEnabledAttribute).value) == false {
                return false
            }
            let role = read(node, kAXRoleAttribute).value as? String
            // Web accessibility providers expose AXEnabled=false for the web
            // control's disabled restriction independently of its default action.
            if role == "AXWebArea" { return false }
            if role == kAXWindowRole {
                return !CFEqual(node, owner) && (fieldWindow.map { CFEqual($0, node) } ?? true)
            }
            current = relation(node, kAXParentAttribute)
        }
        return false
    }

    private static func declaresPress(_ field: AXUIElement) -> Bool {
        var names: CFArray?
        return AXUIElementCopyActionNames(field, &names) == .success
            && (names as? [String])?.contains(kAXPressAction) == true
    }
}
