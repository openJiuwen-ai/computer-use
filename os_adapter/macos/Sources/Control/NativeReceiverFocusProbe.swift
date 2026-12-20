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

    /// The UIKit bridge can expose range editing even while an empty field
    /// leaves the content group as receiver. This only affects how long to
    /// observe a setter. A press still requires the actual search subrole.
    func textGroup(
        for purpose: Purpose, read: (AXUIElement, String) throws -> CFTypeRef?,
        actions: (AXUIElement) throws -> [String]?, rangeWritable: (AXUIElement) throws -> Bool?
    ) rethrows -> AXUIElement? {
        guard try read(field, kAXRoleAttribute) as? String == kAXTextFieldRole,
            try read(previous, kAXRoleAttribute) as? String == kAXGroupRole,
            try AXAccess.enabledValue(read(field, kAXEnabledAttribute)) == true,
            try read(field, kAXValueAttribute) as? String == "", try read(root, kAXFrontmostAttribute) as? Bool == true
        else { return nil }
        let subrole = try read(field, kAXSubroleAttribute) as? String
        switch purpose {
        case .searchPress: guard subrole == "AXSearchField" else { return nil }
        case .focusTiming:
            guard subrole == nil || subrole == "AXSearchField", try rangeWritable(field) == true else { return nil }
        }
        guard let declared = try actions(field), declared.contains(kAXPressAction),
            purpose == .searchPress || declared.contains(kAXCancelAction)
        else { return nil }

        func group(_ start: AXUIElement) throws -> AXUIElement? {
            var node = start
            for _ in 0..<16 {
                guard !CFEqual(node, window) else { return nil }
                if try read(node, kAXSubroleAttribute) as? String == "iOSContentGroup" { return node }
                guard let parent = try read(node, kAXParentAttribute), CFGetTypeID(parent) == AXUIElementGetTypeID(),
                    !CFEqual(node, parent)
                else { return nil }
                node = unsafeDowncast(parent, to: AXUIElement.self)
            }
            return nil
        }
        guard let source = try group(previous), let target = try group(field), CFEqual(source, target) else {
            return nil
        }
        return source
    }

    func textGroup(for purpose: Purpose) throws -> AXUIElement? {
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
