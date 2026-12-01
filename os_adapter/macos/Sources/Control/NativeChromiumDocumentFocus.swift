// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Evidence for focusing the same Chromium document without displacing an editor or selection.
@MainActor enum NativeChromiumDocumentFocus {
    private static let focus = kAXFocusedAttribute as String
    private static let webAreaRole = "AXWebArea"

    /// A restored Electron window can report the original AXFocusedWindow
    /// while its first responder is the NSWindow itself. Reassert the
    /// already focused document only when no editor owns the command.
    static func restoreCommandResponder(_ request: NativeFocusRequest) throws {
        let id = request.window.id
        guard let window = request.element, let foreground = NSWorkspace.shared.frontmostApplication?.processIdentifier,
            foreground != request.window.pid,
            BackgroundEvents.nativeWindowID(window) == id,
            AXAccess.read(window, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole
        else { return }
        let app = AXUIElementCreateApplication(request.window.pid)
        AXUIElementSetMessagingTimeout(app, 0.05)
        func missingResponder() -> Bool {
            NSWorkspace.shared.frontmostApplication?.processIdentifier == foreground
                && AXAccess.read(app, kAXFrontmostAttribute).value as? Bool == true
                && AXAccess.element(app, kAXFocusedWindowAttribute).flatMap(BackgroundEvents.nativeWindowID) == id
                && unreported(AXAccess.read(app, kAXFocusedUIElementAttribute))
        }
        guard missingResponder(), let document = try onlyDocument(
            in: window, deadline: ProcessInfo.processInfo.systemUptime + 0.12, purpose: .command),
            BackgroundEvents.accessibilityProcessID(document) == request.window.pid,
            AXAccess.element(document, kAXWindowAttribute).flatMap(BackgroundEvents.nativeWindowID) == id,
            AXAccess.writable(document, focus).value == true
        else { return }
        func currentDocument() -> Bool {
            AXAccess.read(document, focus).value as? Bool == true
                && acceptsFocus(AXAccess.read(window, kAXFocusedUIElementAttribute), matching: document)
                && acceptsFocus(AXAccess.read(document, kAXFocusedUIElementAttribute), matching: document)
        }
        try request.check()
        try request.target.validate(input: true)
        guard missingResponder(), currentDocument(), collapsedSelection(document) != nil else { return }
        let detail = "restore original web document as keyboard responder"
        var called = false
        _ = AXMessaging.setAttributeValue(document, kAXFocusedAttribute as CFString, kCFBooleanTrue, window: id) {
            called = true
            request.onPreparation(detail)
            request.onNativePreparation(.init(kind: .receiverFocus, phase: .willSend, detail: detail, window: id))
        }
        if called {
            request.onNativePreparation(.init(kind: .receiverFocus, phase: .returned, detail: detail, window: id))
        }
    }

    struct Selection {
        let location: CFIndex?
        let marker: AXTextMarker?

        func matches(_ current: Selection) -> Bool {
            var comparable = false
            if let location, let other = current.location {
                guard location == other else { return false }
                comparable = true
            }
            if let marker, let other = current.marker {
                guard CFEqual(marker, other) else { return false }
                comparable = true
            }
            return comparable
        }
    }

    static func selection(text: AXRead<CFTypeRef>, range: AXRead<CFTypeRef>, markers: AXRead<CFTypeRef>) -> Selection? {
        if case .value(let raw) = text {
            guard let value = raw as? String, value.isEmpty else { return nil }
        } else if !unreported(text) { return nil }

        var location: CFIndex?, marker: AXTextMarker?
        if case .value(let raw) = range {
            var decoded = CFRange()
            guard CFGetTypeID(raw) == AXValueGetTypeID(),
                AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cfRange, &decoded),
                decoded.location >= 0, decoded.length == 0
            else { return nil }
            location = decoded.location
        } else if !unreported(range) { return nil }

        if case .value(let raw) = markers {
            guard CFGetTypeID(raw) == AXTextMarkerRangeGetTypeID() else { return nil }
            let selection = unsafeDowncast(raw, to: AXTextMarkerRange.self)
            let start = AXTextMarkerRangeCopyStartMarker(selection)
            guard CFEqual(start, AXTextMarkerRangeCopyEndMarker(selection)) else { return nil }
            marker = start
        } else if !unreported(markers) { return nil }
        guard location != nil || marker != nil else { return nil }
        return Selection(location: location, marker: marker)
    }

    static func collapsedSelection(_ document: AXUIElement) -> Selection? {
        selection(text: AXAccess.read(document, kAXSelectedTextAttribute),
                  range: AXAccess.read(document, kAXSelectedTextRangeAttribute),
                  markers: AXAccess.read(document, "AXSelectedTextMarkerRange"))
    }

    static func unreported(_ read: AXRead<CFTypeRef>) -> Bool {
        switch read {
        case .unsupported, .unavailable(.noValue): return true
        default: return false
        }
    }

    static func acceptsFocus(_ read: AXRead<CFTypeRef>, matching target: AXUIElement,
                                     windowID: CGWindowID? = nil) -> Bool {
        guard case .value(let raw) = read else { return unreported(read) }
        guard CFGetTypeID(raw) == AXUIElementGetTypeID() else { return false }
        if CFEqual(raw, target) { return true }
        return windowID.map { BackgroundEvents.nativeWindowID(unsafeDowncast(raw, to: AXUIElement.self)) == $0 } ?? false
    }

    enum SearchNode {
        case container
        case document(ownsContentFocus: Bool)
    }

    /// Check the host's other views even after finding a document. The bounded
    /// search must never treat a partially inspected host as a unique match.
    static func findDocument<Node: Hashable>(
        in window: Node, withinBudget: () throws -> Bool,
        classify: (Node) -> SearchNode?, children: (Node, Int) -> [Node]?
    ) rethrows -> Node? {
        var pending = [window], seen = Set<Node>(), document: Node?
        while let node = pending.popLast() {
            guard try withinBudget(), seen.insert(node).inserted, seen.count <= 48 else { return nil }
            if node != window {
                guard let kind = classify(node) else { return nil }
                if case .document(let ownsContentFocus) = kind {
                    guard document == nil else { return nil }
                    document = node
                    // Chromium reports the focused node across its frame tree.
                    // A focused web root already accounts for its descendants.
                    if ownsContentFocus { continue }
                }
            }
            let remaining = 48 - seen.count - pending.count
            guard let next = children(node, remaining), next.count <= remaining else { return nil }
            pending += next
        }
        return document
    }

    enum DocumentPurpose { case drag, command, coldCommand, findEditor }

    static func onlyDocument(in window: AXUIElement, deadline: TimeInterval, purpose: DocumentPurpose = .drag) throws
        -> AXUIElement?
    {
        try findDocument(in: window, withinBudget: {
            try RequestDiagnostics.checkCancellation()
            return ProcessInfo.processInfo.systemUptime < deadline
        }, classify: { node in
            AXUIElementSetMessagingTimeout(node, 0.05)
            guard let role = AXAccess.read(node, kAXRoleAttribute).value as? String,
                ![kAXWindowRole, kAXApplicationRole, kAXSheetRole, "AXPopover"].contains(role)
            else { return nil }
            if role == webAreaRole {
                // Editor lookup queries the provider's text-field index inside this document separately.
                let skipContent = purpose == .findEditor
                    || purpose == .command && AXAccess.read(node, focus).value as? Bool == true
                        && AXAccess.element(node, kAXFocusedUIElementAttribute).map({ CFEqual($0, node) }) == true
                return .document(ownsContentFocus: skipContent)
            }
            let state = AXAccess.read(node, focus)
            if case .value(let value) = state {
                guard value as? Bool == false else { return nil }
            } else if !unreported(state) { return nil }
            return .container
        }, children: { node, limit in
            var count: CFIndex = 0
            switch AXUIElementGetAttributeValueCount(node, kAXChildrenAttribute as CFString, &count) {
            case .attributeUnsupported, .noValue: return []
            case .success:
                guard count >= 0, count <= limit else { return nil }
                if count == 0 { return [] }
                var entries: CFArray?
                guard AXUIElementCopyAttributeValues(node, kAXChildrenAttribute as CFString, 0, count, &entries) == .success,
                    let children = entries as? [AXUIElement], children.count == count
                else { return nil }
                return children
            default: return nil
            }
        })
    }
}
