// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// Forward row membership at the end of a window read. A recycled display
/// field may still answer AX queries as another object with a different role.
@MainActor struct NativeDisplayFieldRows {
    private var lists = [String: (list: AXUIElement, rowsByField: [String: Set<String>])]()
    private let originalRow: (String) -> AXUIElement?

    init(originalRow: @escaping (String) -> AXUIElement?) {
        self.originalRow = originalRow
    }

    mutating func observe(list: AXUIElement, listRef: String, rowRef: String, identifier: String) {
        lists[listRef, default: (list, [:])].rowsByField[identifier, default: []].insert(rowRef)
    }

    mutating func observe(
        _ target: ApplicationElements.Target, actions: [String: Any],
        reference: (AXUIElement) -> String?
    ) {
        guard target.role == kAXTextFieldRole, target.contextComplete,
            let identifier = target.identity.attributes[kAXIdentifierAttribute], !identifier.isEmpty,
            let items = actions["items"] as? [[String: Any]], items.contains(where: { $0["name"] as? String == kAXPressAction }),
            let row = target.ancestors.last, let list = target.ancestors.dropLast().last,
            let rowRef = reference(row), let listRef = reference(list)
        else { return }
        observe(list: list, listRef: listRef, rowRef: rowRef, identifier: identifier)
    }

    static func children(_ list: AXUIElement, limit: Int, remaining: TimeInterval) -> [AXUIElement]? {
        let allowance = min(0.045, remaining)
        guard allowance > 0, AXUIElementSetMessagingTimeout(list, Float(allowance)) == .success else { return nil }
        defer { AXMessaging.configure(list) }
        var current: CFArray?
        guard AXUIElementCopyAttributeValues(list, kAXChildrenAttribute as CFString, 0, limit, &current) == .success
        else { return nil }
        return current as? [AXUIElement]
    }

    func check(
        _ links: inout [[String: Any]], withinBudget: () throws -> Bool,
        children: (AXUIElement, Int) -> [AXUIElement]?
    ) rethrows -> Set<String> {
        guard !lists.isEmpty else { return [] }
        var removedRows = Set<String>()
        for index in links.indices {
            let edge = links[index]
            guard edge["property"] as? String == kAXChildrenAttribute, edge["state"] as? String == "complete",
                let source = edge["source"] as? String, let list = lists[source],
                let targets = edge["targets"] as? [String], edge["offset"] as? Int == 0,
                edge["total"] as? Int == targets.count
            else { continue }
            // Repeated field identifiers on different row objects describe a
            // reusable view structure. They cannot identify a replacement row.
            // One past the ordinary 128-child page distinguishes a complete
            // current list from a prefix, including when its size changed.
            let limit = max(129, targets.count + 1)
            guard list.rowsByField.values.contains(where: { $0.count > 1 }), try withinBudget(),
                let current = children(list.list, limit), current.count < limit
            else { continue }
            let live = Set(current)
            // Repetition selects the list to sample. Once its complete current
            // membership is available it resolves every original row we can identify.
            let gaps = targets.indices.filter { index in
                guard let row = originalRow(targets[index]) else { return false }
                return !live.contains(row)
            }
            guard !gaps.isEmpty else { continue }
            let removed = Set(gaps.map { targets[$0] })
            links[index]["targets"] = targets.filter { !removed.contains($0) }
            links[index]["state"] = "partial"
            links[index]["inspectedCount"] = targets.count
            links[index]["unavailablePositions"] = gaps
            links[index]["detail"] = "display field rows were replaced during collection"
            removedRows.formUnion(removed)
        }
        return removedRows
    }

    static func omitExclusiveBranches(
        _ removedRows: Set<String>, preserving independent: Set<String>,
        nodes: inout [NativeCollectedObservation.Node], links: inout [[String: Any]], unread: inout Set<String>,
        detail: String = "referenced display field rows were replaced during collection"
    ) {
        var forward = [String: [String]]()
        for link in links {
            guard let source = link["source"] as? String, let property = link["property"] as? String,
                property != kAXParentAttribute, property != kAXWindowAttribute,
                link["certainty"] as? String == "confirmed", let targets = link["targets"] as? [String],
                !targets.isEmpty
            else { continue }
            forward[source, default: []].append(contentsOf: targets)
        }
        func reachable(from seeds: Set<String>) -> Set<String> {
            var seen = seeds
            var pending = Array(seeds)
            while let node = pending.popLast() {
                for target in forward[node] ?? [] where seen.insert(target).inserted {
                    pending.append(target)
                }
            }
            return seen
        }
        let affected = reachable(from: removedRows)
        var surviving = independent
        for (source, targets) in forward where !affected.contains(source) {
            surviving.formUnion(targets.lazy.filter(affected.contains))
        }
        let discarded = affected.subtracting(reachable(from: surviving))
        guard !discarded.isEmpty else { return }
        // Keep previously issued object references in the registry. Omit this
        // capture's expired content so projection cannot promote it to roots.
        nodes.removeAll { discarded.contains($0.id) }
        unread.subtract(discarded)
        links = links.compactMap { link in
            guard let source = link["source"] as? String, !discarded.contains(source) else { return nil }
            guard let targets = link["targets"] as? [String], targets.contains(where: discarded.contains)
            else { return link }
            // A surviving object's back-reference may still point at a
            // discarded ancestor. Preserve the other slots and any cursor.
            let offset = link["offset"] as? Int ?? 0
            var position = offset
            var gaps = Set(link["unavailablePositions"] as? [Int] ?? [])
            let inspected = targets.count + gaps.count
            var retained = [String]()
            for target in targets {
                while gaps.contains(position) { position += 1 }
                if discarded.contains(target) { gaps.insert(position) } else { retained.append(target) }
                position += 1
            }
            var result = link
            result["targets"] = retained
            result["offset"] = offset
            result["inspectedCount"] = inspected
            result["unavailablePositions"] = gaps.sorted()
            result["state"] = "partial"
            result["detail"] = [link["detail"] as? String, detail]
                .compactMap { $0 }.joined(separator: "; ")
            return result
        }
    }
}
