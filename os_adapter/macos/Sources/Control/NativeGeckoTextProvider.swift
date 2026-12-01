// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// Gecko's document delegate accepts only a mozAccessible as the argument
/// of AXTextMarkerRangeForUIElement. Resolve the range back into the original
/// editor before applying that provider's text setter semantics.
@MainActor enum NativeGeckoTextProvider {
    struct Proof: Equatable {
        let element: AXUIElement
        let document: AXUIElement
        let window: AXUIElement
        let pid: pid_t

        static func == (lhs: Self, rhs: Self) -> Bool {
            lhs.pid == rhs.pid && CFEqual(lhs.element, rhs.element) && CFEqual(lhs.document, rhs.document)
                && CFEqual(lhs.window, rhs.window)
        }
    }

    private static func identifiesTextMarkerDelegate(_ names: [String]?) -> Bool {
        guard let names else { return false }
        return names.contains("AXMozDebugDescriptionForTextMarker")
            && names.contains("AXMozDebugDescriptionForTextMarkerRange")
    }

    private static func parameters(_ element: AXUIElement) -> [String]? {
        var names: CFArray?
        guard AXUIElementCopyParameterizedAttributeNames(element, &names) == .success else { return nil }
        return names as? [String]
    }

    static func provesEditor<Node>(
        _ element: Node, in document: Node, parameters: (Node) -> [String]?,
        ownsRange: (Node, Node) throws -> Bool
    ) rethrows -> Bool {
        guard identifiesTextMarkerDelegate(parameters(document)) else { return false }
        return try ownsRange(element, document)
    }

    static func containsMarkerOwner<Node>(
        _ owner: Node, element: Node, same: (Node, Node) -> Bool,
        role: (Node) throws -> String?, parent: (Node) throws -> Node?
    ) rethrows -> Bool {
        var current = owner, seen = [Node]()
        for _ in 0..<12 {
            if same(current, element) { return true }
            guard !seen.contains(where: { same(current, $0) }),
                let role = try role(current), role == kAXStaticTextRole || role == kAXGroupRole,
                let next = try parent(current) else { return false }
            seen.append(current)
            current = next
        }
        return false
    }

    private static func ownsRange(_ element: AXUIElement, in document: AXUIElement) throws -> Bool {
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.15)
        func parameter(_ key: String, _ subject: CFTypeRef) throws -> CFTypeRef? {
            try AXMessaging.read(document, until: deadline) {
                var raw: CFTypeRef?
                let status = AXUIElementCopyParameterizedAttributeValue(document, key as CFString, subject, &raw)
                return status == .success ? raw : nil
            }
        }
        guard let raw = try parameter("AXTextMarkerRangeForUIElement", element),
            CFGetTypeID(raw) == AXTextMarkerRangeGetTypeID() else { return false }
        let range = unsafeDowncast(raw, to: AXTextMarkerRange.self)
        // A shared boundary may resolve to the preceding label. Either end
        // resolving to the original field or its text leaf proves ownership.
        for marker in [AXTextMarkerRangeCopyEndMarker(range), AXTextMarkerRangeCopyStartMarker(range)] {
            guard let rawOwner = try parameter("AXUIElementForTextMarker", marker),
                CFGetTypeID(rawOwner) == AXUIElementGetTypeID() else { continue }
            if try containsMarkerOwner(
                unsafeDowncast(rawOwner, to: AXUIElement.self), element: element, same: CFEqual,
                role: { node in try AXMessaging.read(node, until: deadline) { AXAccess.read(node, kAXRoleAttribute).value as? String } },
                parent: { node in try AXMessaging.read(node, until: deadline) { AXAccess.element(node, kAXParentAttribute) } })
            { return true }
        }
        return false
    }

    static func prove(element: AXUIElement, presenterPID: pid_t, originalWindow: () throws -> AXUIElement?) throws
        -> Proof?
    {
        guard NativeKeyboardTextEntry.read(element)?.isPlainTextControl == true, let window = try originalWindow(),
            AXAccess.read(window, kAXRoleAttribute).value as? String == kAXWindowRole
        else { return nil }
        let scope = try NativeKeyboardDeliveryProposal.read(
            element: element, window: window, pid: presenterPID, policy: .localWebNoProcess)
            .interpreter
        guard scope.kind == .localWeb, scope.complete, let document = scope.area,
            try provesEditor(element, in: document, parameters: parameters, ownsRange: ownsRange)
        else { return nil }
        try RequestDiagnostics.checkCancellation()
        return Proof(element: element, document: document, window: window, pid: presenterPID)
    }

    static func needsAtomicReplacement(text: String, value: String?) -> Bool { !text.isEmpty && value?.isEmpty != true }

    static func focused(_ proof: Proof) -> Bool {
        let application = AXUIElementCreateApplication(proof.pid)
        AXUIElementSetMessagingTimeout(application, 0.15)
        guard let current = AXAccess.element(application, kAXFocusedUIElementAttribute), CFEqual(current, proof.element)
        else { return false }
        return AXAccess.read(proof.element, kAXFocusedAttribute).value as? Bool == true
    }

    static func permitsSelectedText(
        replace: Bool, text: String, value: String?, selection: NativeTextSelection?,
        pinnedSelection: NativeTextSelection?
    ) -> Bool {
        if text.isEmpty { return true }
        if replace { return value?.isEmpty == true }
        if let pinnedSelection, selection != pinnedSelection { return false }
        // Gecko's split setter ignores a sole collapsed range. Defaulting
        // to offset zero is faithful only for an empty buffer or known caret 0.
        guard let selection else { return value?.isEmpty == true }
        if selection.count == 0, value?.isEmpty == true { return true }
        return selection.contiguous && selection.location == 0 && selection.length == 0
    }
}
