// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// Optional renderer preparation belongs to the document hosted in the original window.
@MainActor enum NativeWindowWebContent {
    static func focusedDocument(
        along path: [AXUIElement], role: (AXUIElement) throws -> String?,
        isLocalDocument: (AXUIElement) throws -> Bool
    ) rethrows -> Bool {
        for node in path.reversed() {
            guard let kind = try role(node), !kind.isEmpty, kind != "AXUnknown",
                ![kAXWindowRole, kAXSheetRole, "AXPopover"].contains(kind) else { return false }
            if kind == "AXWebArea", try isLocalDocument(node) { return true }
        }
        return false
    }

    static func find(
        in window: AXUIElement, role: (AXUIElement) throws -> String?, children: (AXUIElement) throws -> [AXUIElement],
        isLocalDocument: (AXUIElement) throws -> Bool, withinBudget: () throws -> Bool,
        windowDocument: String? = nil, groupURL: ((AXUIElement) throws -> String?)? = nil
    ) rethrows -> Bool {
        var pending = [window], visited = Set<AXUIElement>()
        var next = 0, endOfWindowChildren = 0
        let webDocument = windowDocument.flatMap { value in
            value.hasPrefix("https://") || value.hasPrefix("http://") ? value : nil
        }
        while next < pending.count && next < 48 {
            guard try withinBudget() else { return false }
            let node = pending[next]
            next += 1
            guard visited.insert(node).inserted, let kind = try role(node) else { continue }
            if kind == "AXWebArea" {
                if try isLocalDocument(node) { return true }
                continue
            }
            // A fully covered renderer can publish only its immediate document
            // host. Do not use a URL from a tab, link, child panel or remote view.
            if next <= endOfWindowChildren, kind == kAXGroupRole, let webDocument,
               try groupURL?(node) == webDocument, try isLocalDocument(node) { return true }
            if node != window && [kAXWindowRole, kAXSheetRole, "AXPopover"].contains(kind) { continue }
            // An optional document probe must not materialize cell contents and scroll the viewport.
            if kind == kAXCellRole || pending.count == 48 { continue }
            pending.append(contentsOf: try children(node).prefix(48 - pending.count))
            if node == window && kind == kAXWindowRole { endOfWindowChildren = pending.count }
        }
        return false
    }

    static func isLocalWebContent(
        in window: AXUIElement?, owner: pid_t, until deadline: TimeInterval, includeDocumentHost: Bool
    ) throws -> Bool {
        guard let window else { return false }
        // Bound optional probes independently. Normal capture still runs if a provider is slow
        // or a cold accessibility tree does not yet expose a document.
        let end = min(deadline, ProcessInfo.processInfo.systemUptime + 0.045)
        func localDocument(_ document: AXUIElement) throws -> Bool {
            guard BackgroundEvents.accessibilityProcessID(document) == owner else { return false }
            let id = try AXMessaging.read(document, until: end) {
                AXAccess.read(document, "ChromeAXNodeId").value as? String
            }
            return NativeProviderTextValueEvidence.nodeID(id) != nil
        }
        // A renderer's active editor can sit underneath a large chrome or table tree.
        // A current parent chain makes this independent of the breadth of that tree.
        let focusDeadline = min(end, ProcessInfo.processInfo.systemUptime + 0.015)
        let app = AXUIElementCreateApplication(owner)
        if let focus = try AXMessaging.read(app, until: focusDeadline, {
            AXAccess.element(app, kAXFocusedUIElementAttribute)
        }), let path = try NativeFocusedReadSeed.path(from: focus, to: window, maximumDepth: 32, parent: { node in
            try AXMessaging.read(node, until: focusDeadline) { AXAccess.element(node, kAXParentAttribute) }
        }, canContinue: { ProcessInfo.processInfo.systemUptime < focusDeadline }) {
            if try focusedDocument(along: path, role: { node in
                try AXMessaging.read(node, until: focusDeadline) { AXAccess.read(node, kAXRoleAttribute).value as? String }
            }, isLocalDocument: localDocument) { return true }
        }
        func address(_ element: AXUIElement, _ attribute: String) throws -> String? {
            try AXMessaging.read(element, until: end) {
                let raw = AXAccess.read(element, attribute).value
                return (raw as? String) ?? (raw as? URL)?.absoluteString
            }
        }
        // Only the existing covered-window visibility lease may use this
        // evidence. It cannot qualify a post-input hit test or an action.
        let document = includeDocumentHost ? try address(window, kAXDocumentAttribute) : nil
        return try find(in: window, role: { node in
            try AXMessaging.read(node, until: end) { AXAccess.read(node, kAXRoleAttribute).value as? String }
        }, children: { node in
            try AXMessaging.read(node, until: end) {
                var values: CFArray?
                guard AXUIElementCopyAttributeValues(node, kAXChildrenAttribute as CFString, 0, 48, &values) == .success
                else { return nil }
                return values as? [AXUIElement]
            } ?? []
        }, isLocalDocument: localDocument, withinBudget: {
            try RequestDiagnostics.checkCancellation()
            return ProcessInfo.processInfo.systemUptime < end
        }, windowDocument: document, groupURL: { try address($0, kAXURLAttribute) })
    }
}
