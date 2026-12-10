// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import Foundation

/// Supplement a forward traversal with hit-tested objects whose AXParent path
/// reaches this exact window. Preserve the original AXChildren facts.
@MainActor enum NativeWindowContentBranch {
    static let maxDuration: TimeInterval = 0.12
    static let maxNodes = 64

    static func isSurface(role: String, subrole: String?, modal: Bool?) -> Bool {
        [kAXWindowRole, kAXSheetRole, kAXDrawerRole, "AXPopover", "AXDialog"].contains(role)
            || [kAXDialogSubrole, kAXSystemDialogSubrole].contains(subrole ?? "") || modal == true
    }

    static func hasUnexposedChildren(_ rootLinks: [[String: Any]]) -> Bool {
        guard let children = rootLinks.first(where: { $0["property"] as? String == kAXChildrenAttribute })
        else { return false }
        switch children["state"] as? String {
        case "absent", "unsupported": return true
        case "complete": return children["total"] as? Int == 0
        default: return false
        }
    }

    static func parent(of node: AXUIElement, until deadline: TimeInterval,
                       api: AXAttributeReader.API = .init()) throws -> AXUIElement? {
        let keys = [kAXRoleAttribute, kAXSubroleAttribute, kAXModalAttribute, kAXParentAttribute] as [String]
        defer { AXMessaging.configure(node) }
        let sample = try AXAttributeReader.read(node, fields: keys, api: api, withinBudget: {
            try RequestDiagnostics.checkCancellation()
            let remaining = deadline - ProcessInfo.processInfo.systemUptime
            return remaining >= 0.001 && AXMessaging.configure(node, timeout: Float(remaining)) == .success
        })
        func value(_ key: String) -> CFTypeRef? {
            sample.fields.first { $0.name == key && $0.status == .success }?.value
        }
        guard let role = value(kAXRoleAttribute) as? String, !role.isEmpty,
              role != kAXApplicationRole,
              !isSurface(role: role, subrole: value(kAXSubroleAttribute) as? String, modal: value(kAXModalAttribute) as? Bool),
              let parent = value(kAXParentAttribute), CFGetTypeID(parent) == AXUIElementGetTypeID()
        else { return nil }
        return unsafeDowncast(parent, to: AXUIElement.self)
    }

    /// An AXChildren list can flatten layout groups. Its target still has to
    /// reach the source before crossing another window, sheet or modal owner.
    /// An embedded view service may own a different PID on that same path.
    static func path(from node: AXUIElement, to ancestor: AXUIElement, until deadline: TimeInterval,
                     api: AXAttributeReader.API = .init()) throws -> [AXUIElement]? {
        try NativeFocusedReadSeed.path(from: node, to: ancestor, maximumDepth: 32, parent: {
            try parent(of: $0, until: deadline, api: api)
        }, canContinue: { ProcessInfo.processInfo.systemUptime < deadline })
    }

    static func discover(
        in root: AXUIElement, pid: pid_t, fields: [AXAttributeReader.Field], until deadline: TimeInterval,
        reachable: (AXUIElement) -> Bool, visit: (AXUIElement, AXUIElement) throws -> Void
    ) throws {
        func bounds(_ element: AXUIElement) throws -> CGRect? {
            func geometry(_ attribute: String) throws -> CFTypeRef? {
                if CFEqual(element, root), let field = fields.first(where: { $0.name == attribute }) { return field.value }
                return try AXMessaging.read(element, until: deadline) { AXAccess.read(element, attribute).value }
            }
            return try AXAccess.rect(position: geometry(kAXPositionAttribute), dimensions: geometry(kAXSizeAttribute))
        }
        guard let frame = try bounds(root), !frame.isEmpty else { return }
        let app = AXUIElementCreateApplication(pid)
        // A blank midpoint or several disjoint content views are both legitimate.
        // These points sample regions of the window. They never dispatch input.
        let offsets = [(0.5, 0.5), (0.25, 0.5), (0.75, 0.5), (0.5, 0.25), (0.5, 0.75),
                       (0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)]
        var points = offsets.map { CGPoint(x: frame.minX + $0.0 * frame.width, y: frame.minY + $0.1 * frame.height) }
        var seen = [AXUIElement](), index = 0
        while index < points.count {
            guard ProcessInfo.processInfo.systemUptime < deadline else { break }
            let point = points[index]
            index += 1
            let hit: AXUIElement? = try AXMessaging.read(app, until: deadline) {
                var value: AXUIElement?
                let status = AXUIElementCopyElementAtPosition(app, Float(point.x), Float(point.y), &value)
                return status == .success ? value : nil
            }
            guard let hit, !reachable(hit), !seen.contains(where: { CFEqual($0, hit) }) else { continue }
            seen.append(hit)
            guard let path = try path(from: hit, to: root, until: deadline),
                  let edge = missingEdge(path: path, root: root, reachable: reachable) else { continue }
            try visit(edge.parent, edge.child)
            // A missing layout and its caption may be siblings. Probe the
            // neighbouring line at either writing edge only after proving an omission.
            if points.count < 32, reachable(edge.child), let rect = try bounds(edge.child) {
                let line = NSFont.systemFontSize * 1.5
                let inset = min(line, rect.width / 2)
                for x in [rect.minX + inset, rect.maxX - inset] {
                    for y in [rect.minY - line, rect.maxY + line] {
                        let adjacent = CGPoint(x: x, y: y)
                        if points.count < 32, frame.contains(adjacent), !points.contains(adjacent) { points.append(adjacent) }
                    }
                }
            }
        }
    }

    static func missingEdge(path: [AXUIElement], root: AXUIElement, reachable: (AXUIElement) -> Bool)
        -> (parent: AXUIElement, child: AXUIElement)? {
        // Forward AXChildren may legitimately flatten an intermediate layout.
        // Attach the missing subtree at the deepest already-reachable parent.
        for (child, parent) in zip(path, path.dropFirst() + [root]) where !reachable(child) && reachable(parent) {
            return (parent, child)
        }
        return nil
    }

    static func property(_ branches: [String]) -> NativeCollectedObservation.NativeProperty {
        let items = branches.map { NativeObservationEncoding.value("AXUIElement", ["ref": $0]) }
        return .raw([
            "key": ["toolkit", "window_content_branches"],
            "value": NativeObservationEncoding.value("CFArray", ["items": items]),
            "read": ["api": "AXUIElementCopyElementAtPosition", "complete": true,
                     "details": NativeObservationEncoding.details([
                        "relation": true, "state": "complete", "certainty": "confirmed", "total": items.count,
                        "source": "application", "membership": "AXParent"
                     ])]
        ])
    }
}
