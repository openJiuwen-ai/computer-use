// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// A focused editor can publish provisional rows while its results settle.
/// Virtual lists can keep the same row objects, reorder them, and replace
/// their button children. Order alone never retires a button.
@MainActor struct NativeRecycledButtonRows {
    struct Row {
        let list: AXUIElement
        let listRef: String
        let parentRef: String
        let row: AXUIElement
        let rowRef: String
        let rowIdentifier: String
        let button: AXUIElement
        let buttonRef: String
        let buttonIdentifier: String
    }

    struct Change {
        let listRef: String
        let order: [String]
        let rowRef: String
        let buttonRef: String

        func confirms(_ links: [[String: Any]]) -> Bool {
            guard NativeRecycledButtonRows.completeChildren(listRef, in: links) == order,
                let children = NativeRecycledButtonRows.completeChildren(rowRef, in: links)
            else { return false }
            return !children.contains(buttonRef)
        }

        func omit(from links: inout [[String: Any]]) {
            guard var targets = NativeRecycledButtonRows.completeChildren(rowRef, in: links),
                let position = targets.firstIndex(of: buttonRef), let index = links.firstIndex(where: {
                $0["source"] as? String == rowRef && $0["property"] as? String == kAXChildrenAttribute
            }) else { return }
            links[index]["inspectedCount"] = targets.count
            targets.remove(at: position)
            links[index]["targets"] = targets
            links[index]["state"] = "partial"
            links[index]["unavailablePositions"] = [position]
            links[index]["detail"] = "a result button left its row during collection"
        }
    }

    private var lists = [String: [Row]]()

    mutating func observe(_ row: Row) {
        lists[row.listRef, default: []].append(row)
    }

    mutating func observe(
        _ target: ApplicationElements.Target, buttonRef: String, editorParent: String,
        reference: (AXUIElement) -> String?, identifier: (String) -> String?
    ) {
        guard target.role == kAXButtonRole, target.contextComplete,
            let buttonIdentifier = target.identity.attributes[kAXIdentifierAttribute], !buttonIdentifier.isEmpty,
            let parent = target.ancestors.dropLast(2).last, reference(parent) == editorParent,
            let list = target.ancestors.dropLast().last, let listRef = reference(list),
            let row = target.ancestors.last, let rowRef = reference(row),
            let rowIdentifier = identifier(rowRef), !rowIdentifier.isEmpty
        else { return }
        observe(.init(list: list, listRef: listRef, parentRef: editorParent, row: row, rowRef: rowRef,
                      rowIdentifier: rowIdentifier, button: target.element, buttonRef: buttonRef,
                      buttonIdentifier: buttonIdentifier))
    }

    nonisolated static func completeChildren(_ source: String, in links: [[String: Any]]) -> [String]? {
        guard let edge = links.first(where: {
            $0["source"] as? String == source && $0["property"] as? String == kAXChildrenAttribute
        }), edge["state"] as? String == "complete", edge["certainty"] as? String == "confirmed",
            edge["offset"] as? Int == 0, let children = edge["targets"] as? [String],
            edge["total"] as? Int == children.count, edge["cursor"] == nil,
            (edge["unavailablePositions"] as? [Int] ?? []).isEmpty
        else { return nil }
        return children
    }

    struct Candidate {
        let first: Row
        let order: [String]
    }

    func candidate(editorParent: String, links: [[String: Any]]) -> Candidate? {
        let candidates = lists.values.compactMap { rows -> Candidate? in
            guard let first = rows.first, first.parentRef == editorParent,
                let order = Self.completeChildren(first.listRef, in: links),
                Set(order).count == order.count, let head = order.first,
                let headChildren = Self.completeChildren(head, in: links)
            else { return nil }
            let members = Set(order.dropFirst())
            let repeated = rows.filter { members.contains($0.rowRef) }
            let headButtons = rows.filter { row in
                row.rowRef == head && headChildren.filter { $0 == row.buttonRef }.count == 1
                    && repeated.contains { $0.rowIdentifier == row.rowIdentifier && $0.buttonIdentifier == row.buttonIdentifier }
            }
            guard headButtons.count == 1, let row = headButtons.first else { return nil }
            return Candidate(first: row, order: order)
        }
        return candidates.count == 1 ? candidates.first : nil
    }

    static func check(
        _ candidate: Candidate, reference: (AXUIElement) -> String?, probeUnmoved: Bool = false,
        children: (AXUIElement, Int) throws -> [AXUIElement]?
    ) rethrows -> Change? {
        let row = candidate.first, oldOrder = candidate.order
        if NativeMetrics.spansEnabled {
            diagnose(["kind": "recycled_action_rows_probe", "rows": oldOrder.count])
        }
        guard let current = try children(row.list, oldOrder.count + 1), current.count == oldOrder.count
        else { return nil }
        let order = current.compactMap(reference)
        guard order.count == oldOrder.count, Set(order) == Set(oldOrder),
            probeUnmoved || (order != oldOrder && order.first != row.rowRef)
        else { return nil }
        // After a proved recent edit the original row's child can change in
        // place. Ordered row movement is only a shortcut for ordinary reads.
        // One past the ordinary AXChildren page distinguishes a complete row
        // from a prefix, including when a replacement adds decoration.
        let limit = 129
        guard let rowChildren = try children(row.row, limit), rowChildren.count < limit else { return nil }
        let oldButtonAttached = rowChildren.contains { CFEqual($0, row.button) }
        if probeUnmoved && NativeMetrics.spansEnabled {
            diagnose(["kind": "recycled_action_rows_membership", "reordered": order != oldOrder,
                      "oldButtonAttached": oldButtonAttached])
        }
        guard !oldButtonAttached,
            let latest = try children(row.list, oldOrder.count + 1), latest.count == current.count,
            zip(latest, current).allSatisfy({ CFEqual($0.0, $0.1) })
        else { return nil }
        return .init(listRef: row.listRef, order: order, rowRef: row.rowRef, buttonRef: row.buttonRef)
    }
}
