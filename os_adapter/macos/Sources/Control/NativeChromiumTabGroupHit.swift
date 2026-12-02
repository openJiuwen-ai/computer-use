// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// The native Chromium Views drag context installs itself as its event targeter.
/// Its DoesIntersectRect always returns false for mouse input even though Cocoa
/// AX hit testing returns the rectangle. For native Views AXDOMClassList is set
/// from View::GetClassName(); a renderer's CSS class has no such meaning.
@MainActor enum NativeChromiumTabGroupHit {
    struct View {
        let role: String?
        let classes: [String]?
        let nodeID: Int32?
    }

    static func ownsMouseBehavior(header: View, hit: View, nativePath: Bool) -> Bool {
        nativePath && header.role == kAXTabGroupRole && header.classes == ["TabGroupHeader"]
            && hit.role == kAXGroupRole && hit.classes == ["TabStrip::TabDragContextImpl"]
            && header.nodeID != nil && hit.nodeID != nil && header.nodeID != hit.nodeID
    }

    private static func view(_ object: AXUIElement, role: String) -> View {
        View(role: role, classes: AXAccess.read(object, "AXDOMClassList").value as? [String],
             nodeID: NativeProviderTextValueEvidence.nodeID(AXAccess.read(object, "ChromeAXNodeId").value as? String))
    }

    static func isOriginalCenter(_ point: CGPoint, target: CGRect, cover: CGRect) -> Bool {
        !target.isEmpty && point == CGPoint(x: target.midX, y: target.midY) && target != cover && cover.contains(target)
    }

    static func sample(target: AXUIElement, hit: AXUIElement, path: [AXUIElement]?,
                       originalFrame: CGRect, at point: CGPoint, until deadline: TimeInterval) throws -> Bool {
        guard let path, let first = path.first, CFEqual(first, target),
            AXAccess.read(target, kAXRoleAttribute).value as? String == kAXTabGroupRole,
            AXAccess.read(hit, kAXRoleAttribute).value as? String == kAXGroupRole,
            let shared = AXAccess.element(hit, kAXParentAttribute),
            let index = path.dropLast().firstIndex(where: { CFEqual($0, shared) }), index > 0,
            let frame = AXAccess.frame(hit), isOriginalCenter(point, target: originalFrame, cover: frame)
        else { return false }
        let header = view(target, role: kAXTabGroupRole), cover = view(hit, role: kAXGroupRole)
        let nativePath = try path.dropLast().allSatisfy { node in
            try RequestDiagnostics.checkCancellation()
            guard ProcessInfo.processInfo.systemUptime < deadline,
                let role = AXAccess.read(node, kAXRoleAttribute).value as? String else { return false }
            return role != "AXWebArea"
        }
        guard ownsMouseBehavior(header: header, hit: cover, nativePath: nativePath) else { return false }
        for level in 1...index {
            try RequestDiagnostics.checkCancellation()
            guard ProcessInfo.processInfo.systemUptime < deadline,
                let children = AXAccess.elements(path[level], kAXChildrenAttribute, limit: 128),
                children.contains(where: { CFEqual($0, path[level - 1]) }),
                level != index || children.contains(where: { CFEqual($0, hit) })
            else { return false }
            for peer in children where !CFEqual(peer, path[level - 1]) && !CFEqual(peer, hit) {
                try RequestDiagnostics.checkCancellation()
                guard ProcessInfo.processInfo.systemUptime < deadline,
                    excludesPeer(at: point, frame: AXAccess.rect(position: AXAccess.read(peer, kAXPositionAttribute).value,
                        dimensions: AXAccess.read(peer, kAXSizeAttribute).value)) else { return false }
            }
        }
        return true
    }

    static func excludesPeer(at point: CGPoint, frame: CGRect?) -> Bool {
        guard let frame else { return false }
        return frame.isEmpty || !frame.contains(point)
    }
}
