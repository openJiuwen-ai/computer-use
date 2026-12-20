// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// Local evidence for waiting on one accepted element focus request. A
/// successful probe means only that the old receiver is still present.
@MainActor struct NativeReceiverFocusProbe {
    let root: AXUIElement
    let window: AXUIElement
    let previous: AXUIElement
    let field: AXUIElement

    func unchanged() throws -> Bool {
        let sample = RequestDiagnostics.metrics?.start(.receiverProbe)
        defer { sample?.end() }
        let end = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.025)
        func matches(_ name: String, _ expected: AXUIElement) throws -> Bool {
            try AXMessaging.read(root, until: end) { AXAccess.element(root, name).map { CFEqual($0, expected) } }
                == true
        }
        func focused(_ node: AXUIElement) throws -> Bool? {
            try AXMessaging.read(node, until: end) { AXAccess.read(node, kAXFocusedAttribute).value as? Bool }
        }
        let active = try AXMessaging.read(root, until: end) {
            AXAccess.read(root, kAXFrontmostAttribute).value as? Bool
        }
        return try active == true && matches(kAXFocusedWindowAttribute, window)
            && matches(kAXFocusedUIElementAttribute, previous) && focused(previous) == true && focused(field) == false
    }

    enum Purpose { case focusTiming, searchPress }

    /// Evidence for one optional shortcut, never a condition on the edit.
    /// A change during the wait must not turn into an early second effect.
    struct TextContext: Equatable {
        let group: AXUIElement
        let popover: AXUIElement?
        let value: String
        let selection: NSRange?
    }

    private static func selection(_ raw: CFTypeRef?, in text: String) -> NSRange? {
        var range = CFRange()
        guard let raw, CFGetTypeID(raw) == AXValueGetTypeID(),
            AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cfRange, &range), range.location >= 0,
            range.length >= 0, range.location <= text.utf16.count, range.length <= text.utf16.count - range.location
        else { return nil }
        return NSRange(location: range.location, length: range.length)
    }

    func textGroup(
        for purpose: Purpose, read: (AXUIElement, String) throws -> CFTypeRef?,
        actions: (AXUIElement) throws -> [String]?, rangeWritable: (AXUIElement) throws -> Bool?
    ) rethrows -> TextContext? {
        guard try read(field, kAXRoleAttribute) as? String == kAXTextFieldRole,
            try read(previous, kAXRoleAttribute) as? String == kAXGroupRole,
            try AXAccess.enabledValue(read(field, kAXEnabledAttribute)) == true,
            try read(root, kAXFrontmostAttribute) as? Bool == true,
            let value = try read(field, kAXValueAttribute) as? String
        else { return nil }
        let subrole = try read(field, kAXSubroleAttribute) as? String
        guard subrole == "AXSearchField" || (purpose == .focusTiming && subrole == nil),
            let declared = try actions(field), declared.contains(kAXPressAction)
        else { return nil }
        // Existing text can belong to a pressable result. Require the editable
        // bridge for that case, preserving the original empty search action.
        if purpose == .focusTiming || !value.isEmpty {
            guard declared.contains(kAXCancelAction), try rangeWritable(field) == true else { return nil }
        }
        // A setter can move the caret before handing over the receiver.
        // For existing text, require a live, coherent selection to shorten
        // the wait. Missing selection data still allows ordinary preparation.
        var selection: NSRange?
        if !value.isEmpty {
            let selected = purpose == .focusTiming ? try read(field, kAXSelectedTextAttribute) as? String : nil
            selection = try Self.selection(read(field, kAXSelectedTextRangeAttribute), in: value)
            if purpose == .focusTiming {
                guard let selection, let selected, (value as NSString).substring(with: selection) == selected else {
                    return nil
                }
            }
        }

        func parent(_ node: AXUIElement) throws -> AXUIElement? {
            guard let raw = try read(node, kAXParentAttribute), CFGetTypeID(raw) == AXUIElementGetTypeID(),
                !CFEqual(node, raw)
            else { return nil }
            return unsafeDowncast(raw, to: AXUIElement.self)
        }

        func group(_ start: AXUIElement) throws -> AXUIElement? {
            var node = start
            for _ in 0..<16 {
                guard !CFEqual(node, window) else { return nil }
                if try read(node, kAXSubroleAttribute) as? String == "iOSContentGroup" { return node }
                guard let next = try parent(node) else { return nil }
                node = next
            }
            return nil
        }
        guard let source = try group(previous), let target = try group(field) else { return nil }
        if CFEqual(source, target) {
            return TextContext(group: target, popover: nil, value: value, selection: selection)
        }

        // Selecting a result can leave the popover's own content root
        // focused. Only return to the main search field of its direct host.
        guard !value.isEmpty, subrole == "AXSearchField", CFEqual(previous, source), let popover = try parent(source),
            try read(popover, kAXRoleAttribute) as? String == "AXPopover",
            try read(popover, kAXModalAttribute) as? Bool != true, try parent(popover) == window,
            try parent(target) == window, try read(source, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
            try read(field, kAXWindowAttribute).map({ CFEqual($0, window) }) == true
        else { return nil }
        return TextContext(group: target, popover: popover, value: value, selection: selection)
    }

    func textGroup(for purpose: Purpose) throws -> TextContext? {
        let budget = purpose == .focusTiming ? 0.025 : 0.1
        let end = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + budget)
        return try textGroup(
            for: purpose,
            read: { node, name in try AXMessaging.read(node, until: end) { AXAccess.read(node, name).value } },
            actions: { node in
                try AXMessaging.read(node, until: end) {
                    var raw: CFArray?
                    guard AXUIElementCopyActionNames(node, &raw) == .success else { return nil }
                    return raw as? [String]
                }
            },
            rangeWritable: { node in
                try AXMessaging.read(node, until: end) { AXAccess.writable(node, kAXSelectedTextRangeAttribute).value }
            })
    }
}
