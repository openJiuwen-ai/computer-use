// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// Accept one fully read, revalidated list without rewriting unrelated facts.
enum NativeRecycledRowsRefresh {
    private typealias Record = NativeCollectedObservation.Record

    static func budget(
        deadline: TimeInterval, startedAt: TimeInterval, fromDeferredRead: Bool,
        clock: @escaping @Sendable () -> TimeInterval
    ) -> ObservationBudget {
        let limit = fromDeferredRead ? deadline : min(deadline, startedAt + 0.16)
        return ObservationBudget(deadline: limit, startedAt: startedAt, clock: clock)
    }

    static func apply(
        _ refreshed: NativeCollectedObservation, replacing change: NativeRecycledButtonRows.Change,
        window: NativeCollectedObservation, nodeLimit: Int
    ) -> NativeCollectedObservation? {
        guard window.session == refreshed.session, window.surface == refreshed.surface,
            window.requestedRelations == refreshed.requestedRelations, refreshed.roots == [change.listRef],
            !refreshed.stopReasons.contains("collection time budget"),
            change.confirms(refreshed.relations),
            let previous = children(of: change.listRef, in: window),
            let current = children(of: change.listRef, in: refreshed),
            current.count == refreshed.nodes.count,
            previous.contains(change.buttonRef), !current.contains(change.buttonRef)
        else { return nil }

        let retired = previous.subtracting(current)
        let outside = window.nodes.filter { !previous.contains($0.id) }
        guard outside.count + current.count <= nodeLimit,
            outside.allSatisfy({ !current.contains($0.id) && !references($0, anyOf: retired) }),
            refreshed.nodes.allSatisfy({ !references($0, anyOf: retired) }),
            window.roots.allSatisfy({ !previous.contains($0) })
        else { return nil }

        let outsideLinks = window.relations.filter { link in
            guard let source = link["source"] as? String else { return true }
            return !previous.contains(source)
        }
        let entering = outsideLinks.filter { link in
            link["property"] as? String == kAXChildrenAttribute
                && (link["targets"] as? [String] ?? []).contains(where: previous.contains)
        }
        guard entering.count == 1,
            (entering.first?["targets"] as? [String] ?? []).filter(previous.contains) == [change.listRef],
            let edges = combinedEdges(outsideLinks, refreshed.relations, retired: retired),
            let resources = combinedResources(window.nativeResources, refreshed.nativeResources, retired: retired),
            let first = window.nodes.firstIndex(where: { previous.contains($0.id) })
        else { return nil }

        var result = window
        result.nodes = outside
        result.nodes.insert(contentsOf: refreshed.nodes, at: first)
        result.relations = edges
        result.unread = Set(window.unread + refreshed.unread)
            .subtracting(result.nodes.map(\.id)).subtracting(retired).sorted()
        result.stopReasons = Set(window.stopReasons + refreshed.stopReasons).sorted()
        result.nativeResources = resources
        return result
    }

    private static func children(of root: String, in observation: NativeCollectedObservation) -> Set<String>? {
        let published = Set(observation.nodes.map(\.id))
        let edges = Dictionary(grouping: observation.relations.filter {
            $0["property"] as? String == kAXChildrenAttribute
        }, by: { $0["source"] as? String ?? "" })
        var pending = [root]
        var reached = Set<String>()
        while let node = pending.popLast() {
            guard published.contains(node), reached.insert(node).inserted, let own = edges[node], own.count == 1
            else { return nil }
            if let children = NativeRecycledButtonRows.completeChildren(node, in: own) {
                pending.append(contentsOf: children)
            } else {
                guard ["absent", "unsupported"].contains(own[0]["state"] as? String ?? ""),
                    (own[0]["targets"] as? [String])?.isEmpty == true
                else { return nil }
            }
        }
        return reached
    }

    private static func combinedEdges(_ outside: [Record], _ refreshed: [Record], retired: Set<String>) -> [Record]? {
        let links = outside + refreshed
        guard links.allSatisfy({ link in
            (link["targets"] as? [String] ?? []).allSatisfy { !retired.contains($0) }
                && !references(link, anyOf: retired)
        }) else { return nil }
        return links
    }

    private static func combinedResources(_ outside: [Record], _ refreshed: [Record], retired: Set<String>) -> [Record]? {
        var resources = outside
        for resource in refreshed {
            guard let id = resource["id"] as? String, !references(resource, anyOf: retired) else { return nil }
            if let retained = resources.first(where: { $0["id"] as? String == id }) {
                guard NSDictionary(dictionary: retained).isEqual(to: resource) else { return nil }
            } else {
                resources.append(resource)
            }
        }
        guard outside.allSatisfy({ !references($0, anyOf: retired) }) else { return nil }
        return resources
    }

    private static func references(_ node: NativeCollectedObservation.Node, anyOf ids: Set<String>) -> Bool {
        if references(node.values, anyOf: ids) || references(node.statuses, anyOf: ids)
            || references(node.actions, anyOf: ids) { return true }
        if node.extra.contains(where: {
            if case .raw(let property) = $0 { return references(property, anyOf: ids) }
            return false
        }) { return true }
        return node.nativeValues.values.contains {
            if case .record(let raw) = $0 { return references(raw, anyOf: ids) }
            return false
        }
    }

    private static func references(_ value: Any, anyOf ids: Set<String>) -> Bool {
        guard !ids.isEmpty else { return false }
        if let record = value as? Record {
            return record.contains { key, member in
                if ["node", "ref"].contains(key), let id = member as? String, ids.contains(id) { return true }
                return references(member, anyOf: ids)
            }
        }
        if let items = value as? [Any] {
            return items.contains { references($0, anyOf: ids) }
        }
        return false
    }
}
