// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// An ordinary left click on an inline group of passive text runs. The
/// original group remains the target. The hit leaf and its point are retained
/// by the native offer and verified again before mouse delivery.
struct NativeTextGroupPoint: Equatable {
    let owner: AXUIElement
    let leaf: AXUIElement
    let window: AXUIElement
    let windowID: CGWindowID
    let point: CGPoint

    static func == (lhs: Self, rhs: Self) -> Bool {
        lhs.windowID == rhs.windowID && lhs.point == rhs.point && CFEqual(lhs.window, rhs.window)
            && CFEqual(lhs.owner, rhs.owner) && CFEqual(lhs.leaf, rhs.leaf)
    }

    /// Direct sibling text runs on a single line, rather than stacked rows,
    /// cover the group's center. Clip the chosen text itself to the viewport.
    static func choose(group: CGRect, visible: CGRect, frames: [CGRect]) -> (index: Int, point: CGPoint)? {
        guard !group.isEmpty, !visible.isEmpty, !frames.isEmpty,
            frames.allSatisfy({
                !$0.isEmpty && !$0.isInfinite && group.contains($0) && $0.minY <= group.midY && group.midY < $0.maxY
            })
        else { return nil }
        let clipped = group.intersection(visible)
        guard !clipped.isNull, !clipped.isEmpty else { return nil }
        let center = CGPoint(x: clipped.midX, y: clipped.midY)
        let hits = frames.indices.filter { frames[$0].contains(center) }
        guard hits.count == 1, let index = hits.first else { return nil }
        let text = frames[index].intersection(clipped)
        let p = CGPoint(x: text.midX, y: text.midY)
        return matches(point: p, visible: clipped, frames: frames, index: index, hitMatches: true) ? (index, p) : nil
    }

    static func matches(point: CGPoint, visible: CGRect, frames: [CGRect], index: Int, hitMatches: Bool) -> Bool {
        hitMatches && visible.contains(point) && frames.indices.contains(index) && frames[index].contains(point)
            && !frames.indices.contains(where: { $0 != index && frames[$0].contains(point) })
    }

    /// Every direct child participates in the same inline content. One unrelated
    /// owner, nested control, or unverified run disqualifies this optional offer.
    static func directTextFrames<Node>(
        owner: Node, nodes: [Node], same: (Node, Node) -> Bool, isStaticLeaf: (Node) throws -> Bool,
        parent: (Node) throws -> Node?, passiveInWindow: (Node) throws -> Bool, frame: (Node) throws -> CGRect?
    ) rethrows -> [CGRect]? {
        guard !nodes.isEmpty, try passiveInWindow(owner) else { return nil }
        var frames = [CGRect]()
        for node in nodes {
            guard try isStaticLeaf(node), let containingGroup = try parent(node), same(containingGroup, owner),
                try passiveInWindow(node), let rect = try frame(node)
            else { return nil }
            frames.append(rect)
        }
        return frames
    }

    static func completeChildren<Node>(
        count: () throws -> Int?, page: (Int, Int) throws -> [Node]?, canContinue: () throws -> Bool
    ) rethrows -> [Node]? {
        guard try canContinue(), let originalCount = try count(), originalCount > 0 else { return nil }
        var nodes = [Node]()
        while nodes.count < originalCount {
            let length = min(16, originalCount - nodes.count)
            guard try canContinue(), let batch = try page(nodes.count, length), batch.count == length else {
                return nil
            }
            nodes.append(contentsOf: batch)
        }
        guard try canContinue(), try count() == originalCount, try canContinue() else { return nil }
        return nodes
    }

    @MainActor private static func content(_ unit: NativeElementPointerUnit, _ viewport: NativeElementViewport) throws
        -> (nodes: [AXUIElement], frames: [CGRect])?
    {
        let owner = unit.element
        let pid = viewport.mapping.pid
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.15)
        func current() throws -> Bool {
            try RequestDiagnostics.checkCancellation()
            return ProcessInfo.processInfo.systemUptime < deadline
        }
        func passive(_ node: AXUIElement) throws -> Bool {
            var names: CFArray?
            guard try current(), unit.inOriginalWindow(node, pid: pid),
                AXUIElementCopyActionNames(node, &names) == .success, let actions = names as? [String],
                actions.allSatisfy({ $0 == kAXShowMenuAction || $0 == "AXScrollToVisible" }),
                AXAccess.enabled(node) != false
            else { return false }
            for attribute in [kAXFocusedAttribute, kAXValueAttribute, kAXSelectedTextAttribute] {
                guard try current() else { return false }
                switch AXAccess.writable(node, attribute) {
                case .value(false), .unsupported, .unavailable(.noValue): continue
                default: return false
                }
            }
            return true
        }
        guard unit.kind == .click, unit.member == nil, unit.logicalWindow == nil, unit.qtComboChoice == nil,
            try current(), AXAccess.read(owner, kAXRoleAttribute).value as? String == kAXGroupRole
        else { return nil }
        // Request complete children, not a truncated prefix that could hide an independent control.
        let nodes = try completeChildren(
            count: {
                var n: CFIndex = 0
                return AXUIElementGetAttributeValueCount(owner, kAXChildrenAttribute as CFString, &n) == .success
                    ? n : nil
            },
            page: { offset, limit -> [AXUIElement]? in
                var raw: CFArray?
                guard
                    AXUIElementCopyAttributeValues(owner, kAXChildrenAttribute as CFString, offset, limit, &raw)
                        == .success
                else { return nil }
                return raw as? [AXUIElement]
            }, canContinue: current)
        guard let nodes else { return nil }
        let frames = try directTextFrames(
            owner: owner, nodes: nodes, same: CFEqual,
            isStaticLeaf: { node in
                guard try current(), AXAccess.read(node, kAXRoleAttribute).value as? String == kAXStaticTextRole else {
                    return false
                }
                var children: CFIndex = 0
                let rc = AXUIElementGetAttributeValueCount(node, kAXChildrenAttribute as CFString, &children)
                return (rc == .success && children == 0) || rc == .noValue || rc == .attributeUnsupported
            }, parent: { node in try current() ? AXAccess.element(node, kAXParentAttribute) : nil },
            passiveInWindow: passive, frame: { node in try current() ? unit.controlFrame(node) : nil })
        guard let frames else { return nil }
        return (nodes, frames)
    }

    @MainActor private static func hit(_ point: CGPoint, pid: pid_t) throws -> AXUIElement? {
        try RequestDiagnostics.checkCancellation()
        let root = AXUIElementCreateApplication(pid)
        let remaining = (RequestDiagnostics.deadline ?? .infinity) - ProcessInfo.processInfo.systemUptime
        guard remaining > 0, AXUIElementSetMessagingTimeout(root, Float(min(0.025, remaining))) == .success else {
            return nil
        }
        var node: AXUIElement?
        return AXUIElementCopyElementAtPosition(root, Float(point.x), Float(point.y), &node) == .success ? node : nil
    }

    @MainActor static func discover(_ unit: NativeElementPointerUnit, _ viewport: NativeElementViewport) throws -> Self?
    {
        let center = CGPoint(x: viewport.clipped.midX, y: viewport.clipped.midY)
        // A full text-group scan is useful only after a point query has returned a
        // direct caption in that caption's own footprint on the original window.
        guard let initial = try hit(center, pid: viewport.mapping.pid),
            unit.inOriginalWindow(initial, pid: viewport.mapping.pid),
            AXAccess.read(initial, kAXRoleAttribute).value as? String == kAXStaticTextRole,
            AXAccess.element(initial, kAXParentAttribute).map({ CFEqual($0, unit.element) }) == true,
            unit.controlFrame(initial)?.contains(center) == true, let parts = try content(unit, viewport),
            let chosen = choose(group: viewport.frame, visible: viewport.clipped, frames: parts.frames),
            CFEqual(initial, parts.nodes[chosen.index]),
            let observed = try hit(chosen.point, pid: viewport.mapping.pid),
            CFEqual(observed, parts.nodes[chosen.index])
        else { return nil }
        return Self(
            owner: unit.element, leaf: observed, window: unit.window, windowID: viewport.mapping.id, point: chosen.point
        )
    }

    @MainActor func confirms(_ unit: NativeElementPointerUnit, _ viewport: NativeElementViewport) throws -> Bool {
        guard CFEqual(owner, unit.element), CFEqual(window, unit.window), viewport.mapping.id == windowID,
            let parts = try Self.content(unit, viewport),
            let index = parts.nodes.firstIndex(where: { CFEqual($0, leaf) }),
            Self.choose(group: viewport.frame, visible: viewport.clipped, frames: parts.frames) != nil,
            let current = try Self.hit(point, pid: viewport.mapping.pid)
        else { return false }
        return Self.matches(
            point: point, visible: viewport.clipped, frames: parts.frames, index: index,
            hitMatches: CFEqual(current, leaf))
    }
}
