// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// One long document branch. Only provider-reported visibility and *current* geometry
/// can exclude an item. Reuse the supplemental checks only within the same layout.
/// A reference, index, and even the whole ordered child array can survive a reflow.
@MainActor final class VisibleBranchIndex {
    private var branch: AXUIElement?
    private var viewport = CGRect.null
    private var window: String?
    private var members = [AXUIElement]()
    private var shown = Set<AXUIElement>()
    private var extras = Set<AXUIElement>()
    private var layout: Int?
    private var clipped = false

    nonisolated static func edge(_ frame: CGRect, in clip: CGRect) -> Bool {
        (frame.height <= 1 && (frame.minY == clip.minY || frame.maxY == clip.maxY))
            || (frame.width <= 1 && (frame.minX == clip.minX || frame.maxX == clip.maxX))
    }

    nonisolated static func canReuse(
        clipped: Bool, layout: Int?, previous: Int?, sameVisible: Bool
    ) -> Bool {
        clipped || (layout != nil && layout == previous && sameVisible)
    }

    nonisolated static func viewportMembers<T: Hashable>(
        _ items: [T], visible: Set<T>, supplement: Set<T>
    ) -> [T]? {
        let included = items.filter { visible.contains($0) }
        // Some providers search a different tree. Do not let a few
        // coincidental matches erase the ordinary geometry fallback.
        guard included.count >= 8, included.count < items.count else { return nil }
        if supplement.isEmpty { return included }
        return items.filter { visible.contains($0) || supplement.contains($0) }
    }

    /// A web provider can omit a fixed-position control from the visible
    /// results for its original scroll area. Probe adjacent columns at the
    /// actual row centers, then accept only hits in this parent's child list.
    nonisolated static func probes(controls: [CGRect], viewport: CGRect) -> [CGPoint] {
        let candidates = controls.filter {
            $0.width >= 20 && $0.width <= 512 && $0.height >= 8 && $0.height <= 128 && $0.intersects(viewport)
        }
        let sizes = Dictionary(grouping: candidates) { [$0.width.rounded(), $0.height.rounded()] }
        guard let boxes = sizes.values.max(by: { $0.count < $1.count }), boxes.count >= 4,
            let first = boxes.first, let left = boxes.map(\.minX).min(), let right = boxes.map(\.maxX).max()
        else { return [] }
        let rows = Set(boxes.map { $0.midY.rounded() }).sorted()
        // A short AX time slice can end mid-grid. Visit the central rows
        // on both sides first and interleave near and far columns.
        let middle = rows.count / 2
        var result = [CGPoint]()
        for row in rows.indices.sorted(by: { abs($0 - middle) < abs($1 - middle) }).prefix(16) {
            let y = rows[row]
            guard y >= viewport.minY && y < viewport.maxY else { continue }
            for factor: CGFloat in [0.5, 1.5] {
                for x in [right + factor * first.width, left - factor * first.width]
                    where x >= viewport.minX && x < viewport.maxX
                {
                    result.append(CGPoint(x: x, y: y))
                    if result.count == 32 { return result }
                }
            }
        }
        return result
    }

    private func neighboringHits(
        _ nodes: [AXUIElement], parent: AXUIElement, scope: VisibleWindow.Scope, until deadline: TimeInterval
    ) throws -> Set<AXUIElement> {
        var pid: pid_t = 0
        guard AXUIElementGetPid(parent, &pid) == .success else { return [] }
        let group = nodes.prefix(96).map { VisibleWindow.Slot($0, parent: nil, scope: scope) }
        try VisibleWindow.sample(group, keys: ["AXFrame"], until: deadline)
        let controls: [CGRect] = group.compactMap { slot in
            guard slot.status == .success, let raw = slot.raw, let value = (raw as [AnyObject]).first,
                CFGetTypeID(value) == AXValueGetTypeID() else { return nil }
            var box = CGRect.zero
            return AXValueGetValue(unsafeDowncast(value, to: AXValue.self), .cgRect, &box) ? box : nil
        }
        let root = AXUIElementCreateApplication(pid)
        var hits = Set<AXUIElement>()
        let until = min(deadline, ProcessInfo.processInfo.systemUptime + 0.007)
        for point in Self.probes(controls: controls, viewport: scope.viewport) {
            guard ProcessInfo.processInfo.systemUptime < until else { break }
            if let hit = try AXMessaging.read(root, until: until, {
                NativeInputWindowQuery.pointHit(at: point, in: root).element
            }) { hits.insert(hit) }
        }
        return hits
    }

    static func visible(_ parent: AXUIElement, limit: Int, until deadline: TimeInterval) throws -> [AXUIElement]? {
        // Search returns descendants in navigation order. Intersect with the live
        // AXChildren below to keep the provider's original structural order.
        let query: [String: Any] = [
            "AXVisibleOnly": true, "AXSearchKey": "AXAnyTypeSearchKey",
            "AXDirection": "AXDirectionNext", "AXResultsLimit": limit,
        ]
        return try AXMessaging.read(parent, until: min(deadline, ProcessInfo.processInfo.systemUptime + 2)) {
            var result: CFTypeRef?
            guard AXUIElementCopyParameterizedAttributeValue(
                parent, "AXUIElementsForSearchPredicate" as CFString, query as NSDictionary, &result) == .success,
                let found = AXAccess.completeElements(result), !found.isEmpty, found.count < limit
            else { return nil }
            return found
        }
    }

    func candidates(
        _ children: [AXUIElement], parent: AXUIElement, window: String, frame: CGRect,
        scope: VisibleWindow.Scope, until deadline: TimeInterval
    ) throws -> [AXUIElement]? {
        guard !frame.isEmpty, children.count >= 256, children.count <= 20_000 else { return nil }
        try RequestDiagnostics.checkCancellation()
        let visible = try Self.visible(parent, limit: min(children.count * 3, 32_768), until: deadline).map(Set.init)
        let layout = AXAccess.read(parent, "AXLayoutCount").value as? Int
        let sameBranch = self.window == window && branch == parent && members == children && viewport == frame
        // A provider collapsing hidden documents into edge strips has no useful
        // offscreen geometry. Its visibility search is live on *every* read.
        if let visible, sameBranch, !visible.isDisjoint(with: children),
            Self.canReuse(clipped: clipped, layout: layout, previous: self.layout, sameVisible: visible == shown) {
            return children.filter { visible.contains($0) || extras.contains($0) }
        }
        if let visible, let direct = Self.viewportMembers(children, visible: visible, supplement: []) {
            let hits = try layout == nil ? [] : neighboringHits(direct, parent: parent, scope: scope, until: deadline)
            branch = parent
            self.window = window
            members = children
            shown = visible
            // A hit is only a candidate. A later layout may omit it from
            // both search and a time-limited probe. Keep a small number of
            // candidates for this same branch. The visible collector always
            // samples their current bounds, focus and content again.
            let previous = sameBranch && !clipped && extras.count <= 32 ? extras : []
            extras = hits.union(previous).intersection(children).subtracting(visible)
            self.layout = layout
            viewport = frame
            clipped = false
            return extras.isEmpty ? direct : Self.viewportMembers(children, visible: visible, supplement: extras)
        }
        var allClipped = true
        var keep = Set<AXUIElement>()
        var collapsed = [[CGFloat]: [AXUIElement]]()
        for start in stride(from: 0, to: children.count, by: 128) {
            let batch = children[start..<min(start + 128, children.count)]
            let group = batch.compactMap { node -> VisibleWindow.Slot? in
                guard visible?.contains(node) != true else { return nil }
                return .init(node, parent: nil, scope: scope)
            }
            try VisibleWindow.sample(group, keys: ["AXFrame", "AXChildren"], until: deadline)
            for slot in group {
                guard slot.status == .success, let raw = slot.raw, CFArrayGetCount(raw) == 2 else {
                    keep.insert(slot.element)
                    continue
                }
                let values = raw as [AnyObject]
                var box = CGRect.zero
                guard CFGetTypeID(values[0]) == AXValueGetTypeID(),
                    AXValueGetValue(unsafeDowncast(values[0], to: AXValue.self), .cgRect, &box),
                    box.minX.isFinite, box.minY.isFinite, box.width.isFinite, box.height.isFinite,
                    !box.isEmpty, VisibleWindow.childArray(values[1])?.isEmpty == true else {
                    keep.insert(slot.element)
                    continue
                }
                if !scope.intersects(box) { allClipped = false; continue }
                if Self.edge(box, in: frame) {
                    collapsed[[box.minX, box.minY, box.width, box.height], default: []].append(slot.element)
                } else {
                    keep.insert(slot.element)
                }
            }
        }
        for (coords, nodes) in collapsed {
            let point = CGPoint(x: coords[0] + coords[2] / 2, y: coords[1] + coords[3] / 2)
            guard nodes.count > 2, let hit = NativeInputWindowQuery.pointHit(at: point).element else {
                keep.formUnion(nodes)
                continue
            }
            if nodes.contains(hit) { keep.insert(hit) }
        }
        clipped = allClipped && !collapsed.isEmpty
        self.window = window
        branch = parent
        viewport = frame
        members = children
        self.layout = layout
        shown = visible ?? []
        extras = keep
        return children.filter { shown.contains($0) || keep.contains($0) }
    }
}
