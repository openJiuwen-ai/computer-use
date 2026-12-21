// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// The former hosted Web editor’s key window for a warm native title handoff.
@MainActor struct NativeHostedKeyboardFocus {
    let root: AXUIElement
    let window: WindowGeometry.WindowMapping
    let receiver: NativeKeyboardRecipient

    static func capture(
        _ state: NativeReceiverSnapshot, application: NSRunningApplication, target: WindowGeometry.WindowMapping
    ) throws -> Self? {
        try RequestDiagnostics.checkCancellation()
        guard let root = reportedWindow(state), let wid = state.reportedFocusWindowID, wid != target.id,
            BackgroundEvents.accessibilityProcessID(root) == target.pid,
            AXAccess.read(root, kAXRoleAttribute).value as? String == kAXWindowRole,
            let editor = try focusedEditor(state, in: root, discover: { try windowFocusedText(in: root) }),
            NativeKeyboardTextEntry.read(editor)?.isPlainTextControl == true,
            let providerPID = BackgroundEvents.accessibilityProcessID(editor), providerPID != target.pid,
            let provider = NativeProcessIdentity.read(providerPID)
        else { return nil }
        do {
            let previous = try NativeWindowUnit(application: application, window: root).mapping()
            guard previous.id == wid, previous.pid == target.pid else { return nil }
            var queries = NativeKeyboardRecipient.Queries()
            if state.rawFocus == nil {
                // A proved local field substitutes only the absent application focus read.
                queries.focusReport = { _ in .element(editor) }
            }
            let receiver = try NativeKeyboardRecipient.resolve(previous, using: queries)
            guard case .hostedWeb = receiver.remoteRoute,
                receiver.pid == target.pid, receiver.presenter == target.pid, receiver.window == wid,
                receiver.process == provider, receiver.remoteElement.map({ CFEqual($0, editor) }) == true
            else { return nil }
            try RequestDiagnostics.checkCancellation()
            return Self(root: root, window: previous, receiver: receiver)
        } catch let error as DriverError where error.code == .inputUnavailable || error.code == .staleTarget {
            try RequestDiagnostics.checkCancellation()
            return nil
        }
    }

    func matches(_ state: NativeReceiverSnapshot) throws -> Bool {
        try RequestDiagnostics.checkCancellation()
        guard let editor = receiver.remoteElement, Self.reportedWindow(state).map({ CFEqual($0, root) }) == true,
            state.reportedFocusWindowID == window.id,
            let focus = Self.focusedEditor(state, in: root, discover: { Self.localTextFocus(editor, in: root) ? editor : nil }),
            CFEqual(focus, editor)
        else { return false }
        do {
            if state.rawFocus == nil { try receiver.validate() }
            else { try receiver.validateFocus() }
            try RequestDiagnostics.checkCancellation()
            return true
        } catch let error as DriverError where error.code == .inputUnavailable || error.code == .staleTarget {
            try RequestDiagnostics.checkCancellation()
            return false
        }
    }

    static func focusedEditor(
        _ state: NativeReceiverSnapshot, in root: AXUIElement, discover: () throws -> AXUIElement?
    ) rethrows -> AXUIElement? {
        if let focus = state.rawFocus {
            guard !CFEqual(root, focus), state.rawLocalFocus == true,
                state.rawFocusOwner.map({ CFEqual($0, root) }) == true
            else { return nil }
            return focus
        }
        guard state.focusReportAbsent else { return nil }
        return try discover()
    }

    private static func reportedWindow(_ state: NativeReceiverSnapshot) -> AXUIElement? {
        guard let reported = state.focusedWindowRead?.value, CFGetTypeID(reported) == AXUIElementGetTypeID() else { return nil }
        return unsafeDowncast(reported, to: AXUIElement.self)
    }

    static func localTextFocus(_ editor: AXUIElement, in root: AXUIElement) -> Bool {
        AXAccess.read(editor, kAXFocusedAttribute).value as? Bool == true
            && AXAccess.element(editor, kAXWindowAttribute).map { CFEqual($0, root) } == true
    }

    /// Hosted AppKit windows may publish a focused field only within their WebArea.
    static func windowFocusedText(
        in root: AXUIElement, documentSelection: ((AXUIElement) -> AXUIElement?)? = nil
    ) throws -> AXUIElement? {
        let limit = 48
        // Optional mark discovery is part of ordinary typing. Only inspect
        // the host and a document's selection, never its entire page or cells.
        let deadline = ProcessInfo.processInfo.systemUptime + (documentSelection == nil ? 0.4 : 0.045)
        func read<T>(_ node: AXUIElement, _ query: () -> T?) throws -> T? {
            guard documentSelection != nil else { return query() }
            return try AXMessaging.read(node, until: deadline, query)
        }
        var pending: [(AXUIElement, Int)] = [(root, 0)], visited: [AXUIElement] = []
        var focused: AXUIElement?
        while let (node, depth) = pending.popLast() {
            try RequestDiagnostics.checkCancellation()
            guard visited.count < limit, depth <= 12, ProcessInfo.processInfo.systemUptime < deadline,
                let role = try read(node, { AXAccess.read(node, kAXRoleAttribute).value as? String })
            else { return nil }
            if visited.contains(where: { CFEqual($0, node) }) { continue }
            visited.append(node)
            if !CFEqual(node, root), [kAXWindowRole, kAXSheetRole, kAXApplicationRole].contains(role) { continue }
            let field: AXUIElement
            if role == "AXWebArea", let documentSelection {
                guard let editor = documentSelection(node) else { continue }
                field = editor
            } else if [kAXTextFieldRole, kAXTextAreaRole].contains(role) {
                field = node
            } else {
                if documentSelection != nil && [kAXCellRole, "AXPopover"].contains(role) { continue }
                let room = limit - visited.count - pending.count
                guard let children = try read(node, { boundedChildren(node, remaining: room) }) else { return nil }
                pending.append(contentsOf: children.reversed().map { ($0, depth + 1) })
                continue
            }
            guard let active = try read(field, { AXAccess.read(field, kAXFocusedAttribute).value as? Bool })
            else { return nil }
            if active {
                guard focused == nil, let owner = try read(field, { AXAccess.element(field, kAXWindowAttribute) }),
                    CFEqual(owner, root) else { return nil }
                focused = field
            }
        }
        return focused
    }

    /// Distinguish a declared leaf from an incomplete child query.
    private static func boundedChildren(_ node: AXUIElement, remaining: Int) -> [AXUIElement]? {
        var count: CFIndex = 0
        switch AXUIElementGetAttributeValueCount(node, kAXChildrenAttribute as CFString, &count) {
        case .attributeUnsupported, .noValue: return []
        case .success: break
        default: return nil
        }
        guard count >= 0, count <= remaining else { return nil }
        if count == 0 { return [] }
        var raw: CFArray?
        guard AXUIElementCopyAttributeValues(node, kAXChildrenAttribute as CFString, 0, count, &raw) == .success
        else { return nil }
        return AXAccess.completeElements(raw, count: count)
    }
}
