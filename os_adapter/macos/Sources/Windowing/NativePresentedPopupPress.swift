// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// An already tracking local popup can accept Press on its own AX leaf, even
/// when the separate physical popup has no entry in the AX window catalogue.
@MainActor struct NativePresentedPopupPress {
    struct Evidence: Equatable {
        let process: NativeProcessIdentity
        let window: CGWindowID
        let host: AXUIElement
        let menu: AXUIElement
        let leaf: AXUIElement
        var applicationPath: [AXUIElement] = []

        var applicationMenu: Bool { !applicationPath.isEmpty }

        static func == (lhs: Self, rhs: Self) -> Bool {
            lhs.process == rhs.process && lhs.window == rhs.window
                && CFEqual(lhs.host, rhs.host) && CFEqual(lhs.menu, rhs.menu) && CFEqual(lhs.leaf, rhs.leaf)
                && lhs.applicationPath.count == rhs.applicationPath.count
                && zip(lhs.applicationPath, rhs.applicationPath).allSatisfy { CFEqual($0, $1) }
        }
    }

    let binding: [String: Any]
    let application: NSRunningApplication
    let evidence: Evidence
    let sample: @MainActor () throws -> Evidence?

    var leaf: AXUIElement { evidence.leaf }

    func requireCurrent(_ raw: Any?) throws {
        let target = try NativeTarget(raw)
        guard NSDictionary(dictionary: binding).isEqual(to: target.wire) else {
            throw DriverError("the retained popup Press binding changed", code: .staleTarget)
        }
        try RequestDiagnostics.checkCancellation()
        guard try sample() == evidence else {
            throw NativeRouteUnavailable(description: "the original popup Press is no longer confirmed")
        }
        try RequestDiagnostics.checkCancellation()
    }

    static func confirmsMembership<Node>(
        leaf: Node, menu: Node, host: Node, same: (Node, Node) -> Bool,
        parent: (Node) throws -> Node?, role: (Node) -> String?, children: (Node) throws -> [Node]?,
        visible: (Node) throws -> [Node]?
    ) rethrows -> Bool {
        guard role(leaf) == kAXMenuItemRole, role(menu) == kAXMenuRole, role(host) == kAXWindowRole,
            let directParent = try parent(leaf), same(directParent, menu),
            let leaves = try visible(menu), leaves.filter({ same($0, leaf) }).count == 1
        else { return false }
        var path = [menu], current = menu
        for _ in 0..<39 {
            guard let ancestor = try parent(current), !path.contains(where: { same($0, ancestor) }) else { return false }
            path.append(ancestor)
            if same(ancestor, host) {
                return try LocalMenuAttachment.confirms(
                    leaf: leaf, ancestors: Array(path.reversed()), window: host, requireKnownRoles: true,
                    same: same, role: role, children: { try children($0) ?? [] })
            }
            current = ancestor
        }
        return false
    }

    /// Prove the current leaf and both roots of a tracking application menu.
    /// The published source can be an outer popup in the same cascade.
    static func applicationMenuPath<Node>(
        leaf: Node, source: Node, bar: Node, same: (Node, Node) -> Bool,
        parent: (Node) throws -> Node?, role: (Node) -> String?, children: (Node) throws -> [Node]?,
        visible: (Node) throws -> [Node]?
    ) rethrows -> [Node]? {
        guard role(leaf) == kAXMenuItemRole, role(source) == kAXMenuRole, role(bar) == kAXMenuBarRole,
            let menu = try parent(leaf), role(menu) == kAXMenuRole,
            let leaves = try visible(menu), leaves.filter({ same($0, leaf) }).count == 1
        else { return nil }

        var path = [leaf, menu]
        var current = menu
        for _ in 0..<16 {
            guard let ancestor = try parent(current), !path.contains(where: { same($0, ancestor) }),
                let siblings = try children(current), siblings.filter({ same($0, path[path.count - 2]) }).count == 1
            else { return nil }
            path.append(ancestor)
            if same(ancestor, bar) {
                guard role(current) == kAXMenuBarItemRole, path.contains(where: { same($0, source) }),
                    let items = try children(bar), items.filter({ same($0, current) }).count == 1
                else { return nil }
                return path
            }
            guard let parentRole = role(ancestor) else { return nil }
            switch (role(current), parentRole) {
            case (kAXMenuRole, kAXMenuItemRole), (kAXMenuRole, kAXMenuBarItemRole),
                (kAXMenuItemRole, kAXMenuRole):
                current = ancestor
            default: return nil
            }
        }
        return nil
    }
}
