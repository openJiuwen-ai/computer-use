// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Spotlight is a non-activating panel. The previous application can still be
/// frontmost while Spotlight's own search field has the keyboard.
@MainActor struct SpotlightPanel {
    let application: AXUIElement
    let field: AXUIElement

    static func shortcutEnabled(_ settings: [String: Any]?) -> Bool {
        guard let entry = settings?["64"] as? [String: Any] else { return true }
        if entry["enabled"] as? Bool == false { return false }
        guard let value = entry["value"] as? [String: Any], let keys = value["parameters"] as? [Int],
            keys.count == 3 else { return true }
        return keys[1] == 49 && keys[2] == Int(CGEventFlags.maskCommand.rawValue)
    }

    static func available() -> AXUIElement? {
        guard AXIsProcessTrusted(), CGPreflightPostEventAccess(),
            shortcutEnabled(UserDefaults(suiteName: "com.apple.symbolichotkeys")?
                .dictionary(forKey: "AppleSymbolicHotKeys")),
            let app = NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.Spotlight")
                .first(where: { $0.bundleURL?.path == "/System/Library/CoreServices/Spotlight.app" })
        else { return nil }
        let owner = AXUIElementCreateApplication(app.processIdentifier)
        // Never toggle a search that was already open when the call began.
        guard AXMessaging.sample(for: 0.08, {
            AXAccess.completeElements(AXAccess.read(owner, kAXWindowsAttribute).value)?.isEmpty
        }) == true else { return nil }
        return owner
    }

    static func focused(in app: AXUIElement) -> Self? {
        AXMessaging.sample(for: 0.06) {
            guard let field = AXAccess.element(app, kAXFocusedUIElementAttribute),
                AXAccess.read(field, kAXSubroleAttribute).value as? String == kAXSearchFieldSubrole,
                AXAccess.read(field, kAXFocusedAttribute).value as? Bool == true,
                AXAccess.element(field, kAXWindowAttribute) != nil else { return nil }
            return Self(application: app, field: field)
        }
    }

    func hasFocus() -> Bool {
        AXMessaging.sample(for: 0.045) {
            guard let current = AXAccess.element(application, kAXFocusedUIElementAttribute),
                CFEqual(field, current) else { return false }
            return AXAccess.read(current, kAXFocusedAttribute).value as? Bool
        } == true
    }

    func text(_ key: String = kAXValueAttribute) -> String? {
        AXMessaging.sample(for: 0.04) { AXAccess.read(field, key).value as? String }
    }

    static func matches(_ name: String, query: String?, identifier: String?, title: String?) -> Bool {
        query == name && title == name
            && identifier?.split(separator: ",").contains("Bundle:com.apple.applications") == true
    }

    /// Follow only the result collection's selection. A matching label elsewhere
    /// (e.g. a web suggestion or a previous result) does not authorize Return.
    func selectedApplication(named name: String) -> Bool {
        AXMessaging.sample(for: 0.08) {
            guard let container = AXAccess.element(field, kAXParentAttribute),
                let query = AXAccess.read(field, kAXValueAttribute).value as? String,
                query == name else { return false }
            for area in Self.children(container) where Self.role(area) == kAXScrollAreaRole {
                for list in Self.children(area) {
                    guard let cells = AXAccess.completeElements(
                        AXAccess.read(list, kAXSelectedChildrenAttribute).value, count: 1),
                        let cell = cells.first,
                        AXAccess.read(cell, kAXSelectedAttribute).value as? Bool == true,
                        let label = Self.children(cell).first(where: { Self.role($0) == kAXStaticTextRole })
                    else { continue }
                    return Self.matches(name, query: query,
                        identifier: AXAccess.read(cell, kAXIdentifierAttribute).value as? String,
                        title: AXAccess.read(label, kAXValueAttribute).value as? String)
                }
            }
            return false
        } == true
    }

    private static func children(_ node: AXUIElement) -> [AXUIElement] {
        AXAccess.forwardMembers(AXAccess.read(node, kAXChildrenAttribute).value) ?? []
    }

    private static func role(_ node: AXUIElement) -> String? {
        AXAccess.read(node, kAXRoleAttribute).value as? String
    }
}
