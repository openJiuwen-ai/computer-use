// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A floating Chromium view accepts unpressed moves while its app is inactive.
/// AppKit still needs the original view as first responder. The optional web
/// root preparation is scoped to that one window and does not activate it.
@MainActor enum NativeChromiumDragFocus {
    private static let webAreaRole = "AXWebArea"
    private static let focus = kAXFocusedAttribute as String

    static func floatingWindow(_ host: WindowGeometry.WindowMapping, foreground: pid_t) -> Bool {
        guard foreground != host.pid, NSWorkspace.shared.frontmostApplication?.processIdentifier == foreground,
            let row = WindowServerInfo.window(host.id),
            (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == host.pid,
            let bounds = row[kCGWindowBounds as String] as? [String: Any],
            CGRect(dictionaryRepresentation: bounds as CFDictionary) == host.frame
        else { return false }
        return (row[kCGWindowLayer as String] as? NSNumber)?.intValue == Int(CGWindowLevelForKey(.floatingWindow))
    }

    struct Candidate {
        let root: AXUIElement
        let url: URL
        let selection: NativeChromiumDocumentFocus.Selection
        let foreground: pid_t
    }

    static func candidate(
        application: NSRunningApplication, host: WindowGeometry.WindowMapping, point: CGPoint, foreground: pid_t
    ) throws -> Candidate? {
        guard application.processIdentifier == host.pid, floatingWindow(host, foreground: foreground),
            host.frame.contains(point),
            let hit = NativeInputWindowQuery.pointHit(at: point, application: host.pid).element
        else { return nil }
        let deadline = ProcessInfo.processInfo.systemUptime + 0.12
        var root: AXUIElement?, window: AXUIElement?, current: AXUIElement? = hit
        var seen = [AXUIElement]()
        while let node = current, seen.count < 16, ProcessInfo.processInfo.systemUptime < deadline {
            try RequestDiagnostics.checkCancellation()
            guard !seen.contains(where: { CFEqual($0, node) }) else { return nil }
            seen.append(node)
            AXUIElementSetMessagingTimeout(node, 0.05)
            guard let role = AXAccess.read(node, kAXRoleAttribute).value as? String else { return nil }
            if role == kAXWindowRole {
                guard BackgroundEvents.nativeWindowID(node) == host.id else { return nil }
                window = node
                break
            }
            if [kAXSheetRole, kAXApplicationRole, "AXPopover"].contains(role) { return nil }
            if role == webAreaRole {
                guard root == nil else { return nil }
                root = node
            }
            current = AXAccess.element(node, kAXParentAttribute)
        }
        guard let root, let window, let owner = AXAccess.element(root, kAXWindowAttribute),
            BackgroundEvents.nativeWindowID(owner) == host.id,
            WindowGeometry.hint(root)?.frame?.contains(point) == true,
            let url = webURL(root),
            AXAccess.read(root, focus).value as? Bool == true,
            AXAccess.writable(root, focus).value == true
        else { return nil }
        let app = AXUIElementCreateApplication(host.pid)
        AXUIElementSetMessagingTimeout(app, 0.05)
        guard NativeChromiumDocumentFocus.acceptsFocus(
                AXAccess.read(app, kAXFocusedWindowAttribute), matching: window, windowID: host.id),
            NativeChromiumDocumentFocus.acceptsFocus(AXAccess.read(app, kAXFocusedUIElementAttribute), matching: root),
            NativeChromiumDocumentFocus.acceptsFocus(AXAccess.read(window, kAXFocusedUIElementAttribute), matching: root),
            NativeChromiumDocumentFocus.acceptsFocus(AXAccess.read(root, kAXFocusedUIElementAttribute), matching: root),
            let unique = try NativeChromiumDocumentFocus.onlyDocument(in: window, deadline: deadline), CFEqual(root, unique),
            let selection = NativeChromiumDocumentFocus.collapsedSelection(root)
        else { return nil }
        return Candidate(root: root, url: url, selection: selection, foreground: foreground)
    }

    static func remainsOriginal(
        _ previous: Candidate, application: NSRunningApplication, host: WindowGeometry.WindowMapping, point: CGPoint
    ) throws -> Bool {
        guard let now = try candidate(application: application, host: host, point: point,
                                      foreground: previous.foreground)
        else { return false }
        return CFEqual(previous.root, now.root) && previous.url == now.url && previous.selection.matches(now.selection)
    }

    private static func webURL(_ node: AXUIElement) -> URL? {
        let raw = AXAccess.read(node, kAXURLAttribute).value
        return (raw as? URL) ?? (raw as? String).flatMap(URL.init(string:))
    }

}
