// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// Some windows return an empty AXChildren array while their hit-tested content
/// has a real AXParent path to the window. Only this optional read uses that path.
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
        visit: (AXUIElement) throws -> Void
    ) throws {
        func geometry(_ attribute: String) throws -> CFTypeRef? {
            if let field = fields.first(where: { $0.name == attribute }) { return field.value }
            return try AXMessaging.read(root, until: deadline) { AXAccess.read(root, attribute).value }
        }
        guard let frame = try AXAccess.rect(position: geometry(kAXPositionAttribute), dimensions: geometry(kAXSizeAttribute)),
              !frame.isEmpty else { return }
        let app = AXUIElementCreateApplication(pid)
        // A blank midpoint or several disjoint content views are both legitimate.
        // These points sample regions of the window. They never dispatch input.
        let offsets = [(0.5, 0.5), (0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)]
        var seen = [AXUIElement]()
        for (x, y) in offsets {
            guard ProcessInfo.processInfo.systemUptime < deadline else { break }
            let hit: AXUIElement? = try AXMessaging.read(app, until: deadline) {
                var value: AXUIElement?
                let status = AXUIElementCopyElementAtPosition(
                    app, Float(frame.minX + x * frame.width), Float(frame.minY + y * frame.height), &value)
                return status == .success ? value : nil
            }
            guard let hit, !seen.contains(where: { CFEqual($0, hit) }) else { continue }
            if let path = try path(from: hit, to: root, until: deadline), let top = path.last {
                // Expanding the top child also exposes unhit siblings. Retain
                // each native branch once even when several samples land in it.
                if !seen.contains(where: { CFEqual($0, top) }) { try visit(top) }
                seen.append(contentsOf: path)
            } else {
                seen.append(hit)
            }
        }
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
