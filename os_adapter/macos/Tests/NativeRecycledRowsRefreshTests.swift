// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeRecycledRowsRefreshTests: XCTestCase {
    @MainActor private struct Fixture {
        let registry = ApplicationElements()
        let old = AXUIElementCreateApplication(101)
        let replacement = AXUIElementCreateApplication(102)

        func register(_ element: AXUIElement) -> String {
            let app = NSRunningApplication.current
            let key = ApplicationElements.Identity(
                pid: app.processIdentifier, launched: app.launchDate, element: element, scope: "window")
            let identity = ElementIdentity(facts: .init(values: [
                kAXRoleAttribute: kAXButtonRole, kAXIdentifierAttribute: "result-button"
            ]))
            let target = ApplicationElements.Target(
                application: app, launched: app.launchDate, element: element, scope: "window", role: kAXButtonRole,
                identity: identity)
            return registry.observe(key, evidence: .init(identity: identity, provider: nil, context: []), value: target)
        }

        func edge(
            _ source: String, _ targets: [String], property: String = kAXChildrenAttribute
        ) -> NativeCollectedObservation.Record {
            let array = AXRelationReader.arrayProperties.contains(property)
            return [
                "source": source, "property": property, "targets": targets, "state": "complete",
                "certainty": "confirmed", "offset": 0, "total": targets.count,
                "nativeType": array ? "CFArray" : "AXUIElement",
                "nativeAPI": array ? "AXUIElementCopyAttributeValues" : "AXUIElementCopyAttributeValue"
            ]
        }

        func node(
            _ id: String, _ role: String, title: String? = nil, position: CGPoint? = nil
        ) -> NativeCollectedObservation.Node {
            var fields: [String: Any] = [kAXRoleAttribute: role]
            if let title { fields[kAXTitleAttribute] = title }
            let keys = (Array(fields.keys) + (position == nil ? [] : [kAXPositionAttribute])).sorted()
            let items = role == kAXButtonRole ? [["name": kAXPressAction]] : []
            var record = NativeCollectedObservation.Node(
                id: id, requested: keys, values: fields, statuses: [:], actions: ["state": "complete", "items": items],
                read: .batch(fields: keys, status: AXError.success.rawValue, queried: true), nativeReads: [:])
            if let position {
                record.nativeValues[kAXPositionAttribute] = .point(Double(position.x), Double(position.y))
            }
            return record
        }

        func batch(
            root: String, nodes: [NativeCollectedObservation.Node], links: [NativeCollectedObservation.Record],
            stopReasons: [String] = []
        ) -> NativeCollectedObservation {
            .init(
                session: "session", surface: "window", stamp: .init(id: root, startedAt: 0, completedAt: 1),
                roots: [root], nodes: nodes, relations: links, requestedRelations: [kAXChildrenAttribute],
                stopReasons: stopReasons)
        }

        func window(oldRef: String, crossReference: Bool = false) -> NativeCollectedObservation {
            var links = [
                edge("window", ["editor", "side"]), edge("editor", ["list"]), edge("side", []),
                edge("list", ["first", "second"]), edge("first", [oldRef]), edge("second", ["same-button"]),
                edge(oldRef, []), edge("same-button", []),
            ]
            if crossReference { links.append(edge("side", [oldRef], property: kAXTitleUIElementAttribute)) }
            return batch(root: "window", nodes: [
                node("window", kAXWindowRole),
                node("editor", kAXGroupRole),
                node("side", kAXStaticTextRole, title: "independent window content"),
                node("list", kAXListRole),
                node("first", kAXRowRole),
                node(oldRef, kAXButtonRole, title: "old label"),
                node("second", kAXRowRole),
                node("same-button", kAXButtonRole, title: "same button"),
            ], links: links)
        }

        func branch(newRef: String, stopReasons: [String] = []) -> NativeCollectedObservation {
            batch(root: "list", nodes: [
                node("list", kAXListRole),
                node("second", kAXRowRole),
                node("same-button", kAXButtonRole, title: "same button"),
                node("first", kAXRowRole),
                node(newRef, kAXButtonRole, title: "current label", position: .init(x: 48, y: 72)),
            ], links: [
                edge("list", ["second", "first"]), edge("second", ["same-button"]), edge("same-button", []),
                edge("first", [newRef]), edge(newRef, []),
            ], stopReasons: stopReasons)
        }

        func change(oldRef: String) -> NativeRecycledButtonRows.Change {
            .init(listRef: "list", order: ["second", "first"], rowRef: "first", buttonRef: oldRef)
        }
    }

    func testRefreshPublishesCurrentOrderedRowsAndKeepsOriginalWindowAndReferences() throws {
        let f = Fixture()
        let oldRef = f.register(f.old)
        let newRef = f.register(f.replacement)
        let window = f.window(oldRef: oldRef)
        let result = try XCTUnwrap(NativeRecycledRowsRefresh.apply(
            f.branch(newRef: newRef), replacing: f.change(oldRef: oldRef), window: window,
            nodeLimit: window.nodes.count))
        XCTAssertEqual(result.roots, ["window"])
        XCTAssertEqual(result.stamp.id, window.stamp.id)
        XCTAssertEqual(Set(result.nodes.map(\.id)),
                       Set(["window", "editor", "side", "list", "first", "second", "same-button", newRef]))
        XCTAssertTrue(CFEqual(try XCTUnwrap(f.registry.target(oldRef)).element, f.old))
        XCTAssertTrue(CFEqual(try XCTUnwrap(f.registry.target(newRef)).element, f.replacement))

        let published = NativeObservationEncoding.publish(result).record()
        let nodes = try XCTUnwrap(published["nodes"] as? [[String: Any]])
        func property(_ id: String, _ namespace: String, _ name: String) throws -> [String: Any] {
            let node = try XCTUnwrap(nodes.first { $0["id"] as? String == id })
            let properties = try XCTUnwrap(node["properties"] as? [[String: Any]])
            return try XCTUnwrap(properties.first { $0["key"] as? [String] == [namespace, name] })
        }
        func data(_ property: [String: Any]) throws -> Any {
            let value = try XCTUnwrap(property["value"] as? [String: Any])
            return try XCTUnwrap(value["data"])
        }
        func children(_ id: String) throws -> [String] {
            let payload = try XCTUnwrap(data(property(id, "macos.ax", kAXChildrenAttribute)) as? [String: Any])
            let items = try XCTUnwrap(payload["items"] as? [[String: Any]])
            return try items.map { try XCTUnwrap((($0["data"] as? [String: Any])?["ref"]) as? String) }
        }
        XCTAssertEqual(try children("window"), ["editor", "side"])
        XCTAssertEqual(try children("editor"), ["list"])
        XCTAssertEqual(try children("list"), ["second", "first"])
        XCTAssertEqual(try children("second"), ["same-button"])
        XCTAssertEqual(try children("first"), [newRef])
        XCTAssertEqual(
            try data(property("side", "macos.ax", kAXTitleAttribute)) as? String, "independent window content")
        XCTAssertEqual(try data(property(newRef, "macos.ax", kAXTitleAttribute)) as? String, "current label")
        let position = try property(newRef, "macos.ax", kAXPositionAttribute)["value"] as? [String: Any]
        XCTAssertEqual(position?["nativeType"] as? String, "AXValue.CGPoint")
        let fields = try XCTUnwrap((position?["data"] as? [String: Any])?["fields"] as? [[Any]])
        let coordinates = try fields.map { field in
            try XCTUnwrap(field.last as? [String: Any])["data"] as? Double
        }
        XCTAssertEqual(coordinates, [48, 72])
        XCTAssertEqual(
            result.nodes.first { $0.id == newRef }?.actions["items"] as? [[String: String]], [["name": kAXPressAction]])
        XCTAssertFalse(nodes.contains { $0["id"] as? String == oldRef })
    }

    func testRejectsRefreshCutShortByCollectionBudget() {
        let f = Fixture()
        let oldRef = f.register(f.old)
        let window = f.window(oldRef: oldRef)
        let stopped = f.branch(newRef: f.register(f.replacement), stopReasons: ["collection time budget"])
        XCTAssertNil(NativeRecycledRowsRefresh.apply(
            stopped, replacing: f.change(oldRef: oldRef), window: window, nodeLimit: window.nodes.count))
    }

    func testConfirmedRowCanBecomeEmptyWithoutAnotherNewButton() throws {
        let f = Fixture(), old = "old"
        var branch = f.branch(newRef: "temporary")
        branch.nodes.removeAll { $0.id == "temporary" }
        branch.relations = [f.edge("list", ["second", "first"]), f.edge("first", []),
                            f.edge("second", ["same-button"]), f.edge("same-button", [])]
        let result = try XCTUnwrap(NativeRecycledRowsRefresh.apply(branch, replacing: f.change(oldRef: old),
            window: f.window(oldRef: old), nodeLimit: 20))
        XCTAssertFalse(result.nodes.contains { $0.id == old })
        XCTAssertEqual(NativeRecycledButtonRows.completeChildren("first", in: result.relations), [])
    }

    func testConfirmedDeferredRefreshCanUseRemainingTimeFromTheSameRead() {
        let deadline = 2.0
        let startedAt = 1.6
        let ordinary = NativeRecycledRowsRefresh.budget(
            deadline: deadline, startedAt: startedAt, fromDeferredRead: false, clock: { 1.8 })
        let deferred = NativeRecycledRowsRefresh.budget(
            deadline: deadline, startedAt: startedAt, fromDeferredRead: true, clock: { 1.8 })

        XCTAssertFalse(ordinary.canCollect())
        XCTAssertTrue(deferred.canCollect())
        XCTAssertLessThan(deferred.collectionDeadline, deadline)
    }

    func testRefreshKeepsTheWindowProfileAndReplacesItsFollowedRowRelation() throws {
        let f = Fixture()
        let oldRef = f.register(f.old)
        var window = f.window(oldRef: oldRef)
        var refreshed = f.branch(newRef: f.register(f.replacement))
        window.requestedRelations?.append(kAXRowsAttribute)
        refreshed.requestedRelations?.append(kAXRowsAttribute)
        window.relations.append(f.edge("list", ["first", "second"], property: kAXRowsAttribute))
        refreshed.relations.append(f.edge("list", ["second", "first"], property: kAXRowsAttribute))

        let result = try XCTUnwrap(NativeRecycledRowsRefresh.apply(
            refreshed, replacing: f.change(oldRef: oldRef), window: window, nodeLimit: window.nodes.count))
        XCTAssertEqual(result.requestedRelations, window.requestedRelations)
        let rows = result.relations.filter {
            $0["source"] as? String == "list" && $0["property"] as? String == kAXRowsAttribute
        }
        XCTAssertEqual(rows.count, 1)
        XCTAssertEqual(rows.first?["targets"] as? [String], ["second", "first"])
    }

    func testRejectsRefreshWhenAnotherWindowBranchStillReferencesOldButton() {
        let f = Fixture()
        let oldRef = f.register(f.old)
        let window = f.window(oldRef: oldRef, crossReference: true)
        XCTAssertNil(NativeRecycledRowsRefresh.apply(
            f.branch(newRef: f.register(f.replacement)), replacing: f.change(oldRef: oldRef), window: window,
            nodeLimit: window.nodes.count))
    }

    func testRejectsRefreshWhenOutsideNativeValueStillReferencesOldButton() throws {
        let f = Fixture()
        let oldRef = f.register(f.old)
        var window = f.window(oldRef: oldRef)
        let outside = try XCTUnwrap(window.nodes.firstIndex { $0.id == "side" })
        window.nodes[outside].nativeValues[kAXTitleAttribute] = .record(
            NativeObservationEncoding.value("AXUIElement", ["ref": oldRef]))
        XCTAssertNil(NativeRecycledRowsRefresh.apply(
            f.branch(newRef: f.register(f.replacement)), replacing: f.change(oldRef: oldRef), window: window,
            nodeLimit: window.nodes.count))
    }

    func testRejectsRefreshWhenCandidateRowChildrenAreIncomplete() throws {
        let f = Fixture()
        let oldRef = f.register(f.old)
        let window = f.window(oldRef: oldRef)
        var refreshed = f.branch(newRef: f.register(f.replacement))
        let row = try XCTUnwrap(refreshed.relations.firstIndex { $0["source"] as? String == "first" })
        refreshed.relations[row]["state"] = "partial"
        refreshed.relations[row]["detail"] = "native relation changed during collection"
        XCTAssertNil(NativeRecycledRowsRefresh.apply(
            refreshed, replacing: f.change(oldRef: oldRef), window: window, nodeLimit: window.nodes.count))
    }
}
