// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// Keyboard text entry is a separate mechanism from AX text setters. These
/// facts apply only to the original object and never make AXEditable true.
struct NativeKeyboardTextEntry: Equatable {
    let role: String
    let subrole: String?

    var isPlainTextControl: Bool { [kAXTextFieldRole, kAXTextAreaRole].contains(role) }

    // A protected field still receives the user's keystrokes. Its metadata
    // may explain an occupied keyboard but cannot admit SDK text input.
    enum TypingControl { case ordinary, secure }

    static func typingControl(
        role: String?, enabled: AXRead<CFTypeRef>, field: (String) -> AXRead<CFTypeRef>
    ) -> TypingControl? {
        guard let entry = inspect(role: role, enabled: enabled, field: field), entry.isPlainTextControl
        else { return nil }
        return entry.subrole == kAXSecureTextFieldSubrole ? .secure : .ordinary
    }

    @MainActor static func typingControl(_ element: AXUIElement) -> TypingControl? {
        typingControl(role: AXAccess.read(element, kAXRoleAttribute).value as? String,
                      enabled: AXAccess.read(element, kAXEnabledAttribute), field: { AXAccess.read(element, $0) })
    }

    static func read(
        role: String?, enabled: AXRead<CFTypeRef>, field: (String) -> AXRead<CFTypeRef>
    ) -> Self? {
        guard let entry = inspect(role: role, enabled: enabled, field: field),
            entry.subrole != kAXSecureTextFieldSubrole else { return nil }
        return entry
    }

    private static func inspect(
        role: String?, enabled: AXRead<CFTypeRef>, field: (String) -> AXRead<CFTypeRef>
    ) -> Self? {
        guard let role, [kAXTextFieldRole, kAXTextAreaRole, kAXComboBoxRole].contains(role)
        else { return nil }
        switch enabled {
        case .value(let raw) where AXAccess.enabledValue(raw) == true: break
        case .unsupported, .unavailable(.noValue): break
        default: return nil
        }
        guard field("AXEditable").value as? Bool != false, field("AXReadOnly").value as? Bool != true
        else { return nil }
        let subrole: String?
        switch field(kAXSubroleAttribute) {
        case .value(let raw):
            guard let value = raw as? String else { return nil }
            subrole = value
        case .unsupported, .unavailable(.noValue): subrole = nil
        default: return nil
        }
        return .init(role: role, subrole: subrole)
    }

    /// Bound optional whole-value observations in UTF-16 code units.
    static let observationLimit = 64 * 1024

    /// The editor may change its protection while input is pending.
    /// Recheck at each optional read, independently of keyboard admission.
    static func permitsContentRead(_ field: (String) -> AXRead<CFTypeRef>) -> Bool {
        switch field(kAXSubroleAttribute) {
        case .value(let raw):
            guard let subrole = raw as? String, subrole != kAXSecureTextFieldSubrole else { return false }
        case .unsupported, .unavailable(.noValue): break
        default: return false
        }
        switch field("AXProtectedContent") {
        case .value(let raw) where AXAccess.enabledValue(raw) == false: break
        case .unsupported, .unavailable(.noValue): break
        default: return false
        }
        return true
    }

    /// Readable selection alone also exists on read-only articles. A document
    /// editing host owns its editing range and accepts changes to its text.
    static func editingDocument(ownsEditableRange: Bool, valueWritable: Bool, selectedTextWritable: Bool) -> Bool {
        ownsEditableRange && valueWritable && selectedTextWritable
    }

    @MainActor static func editingDocument(_ element: AXUIElement) -> Bool {
        guard AXAccess.read(element, kAXRoleAttribute).value as? String == "AXWebArea",
            AXAccess.read(element, "AXReadOnly").value as? Bool != true
        else { return false }
        return editingDocument(
            ownsEditableRange: AXAccess.element(element, "AXEditableAncestor").map { CFEqual($0, element) } == true,
            valueWritable: AXAccess.writable(element, kAXValueAttribute).value == true,
            selectedTextWritable: AXAccess.writable(element, kAXSelectedTextAttribute).value == true)
    }

    @MainActor static func read(_ element: AXUIElement) -> Self? {
        read(role: AXAccess.read(element, kAXRoleAttribute).value as? String,
             enabled: AXAccess.read(element, kAXEnabledAttribute), field: { AXAccess.read(element, $0) })
    }

    /// A focused Web number field or combo box can consume ordinary layout keys
    /// without publishing AXEditable. This does not qualify it for AX writes,
    /// range replacement, or a process-local Unicode input client.
    static func acceptsFocusedLayoutKeys(_ field: (String) -> AXRead<CFTypeRef>) -> Bool {
        let editable = field("AXEditable").value as? Bool
        guard editable != false, field("AXReadOnly").value as? Bool != true,
            field(kAXEnabledAttribute).value as? Bool != false,
            field(kAXSubroleAttribute).value as? String != kAXSecureTextFieldSubrole,
            field("AXProtectedContent").value as? Bool != true else { return false }
        if editable == true { return true }
        let role = field(kAXRoleAttribute).value as? String
        return role == kAXIncrementorRole || role == kAXComboBoxRole
    }

    func selection(_ field: (String) -> AXRead<CFTypeRef>) -> NativeTextSelection? {
        // Scalar containers can expose a display Value without owning any
        // text receiver. Require the actual text protocol on those objects.
        if isPlainTextControl, let value = field(kAXValueAttribute).value as? String {
            guard let selection = NativeTextSelection.readBeforeRanges(field),
                selection.count == value.utf16.count, selection.contiguous, selection.location != nil
            else { return nil }
            return selection
        }
        guard let selectedText = field(kAXSelectedTextAttribute).value as? String,
            let selection = NativeTextSelection.readBeforeRanges(field, allowValueFallback: false),
            selection.contiguous, selection.location != nil, selection.length == selectedText.utf16.count
        else { return nil }
        return selection
    }

    @MainActor func selection(_ element: AXUIElement) -> NativeTextSelection? {
        selection { AXAccess.read(element, $0) }
    }
}
