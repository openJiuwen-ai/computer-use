// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeDisplayFieldRowsTests: XCTestCase {
    func testRepeatedPressableFieldRowsAreSampledWithoutPlaceholderOrDisabledState() {
        let list = AXUIElementCreateApplication(10)
        let first = AXUIElementCreateApplication(11), second = AXUIElementCreateApplication(12)
        let retained = ["list": list, "first": first, "second": second]
        var sample = NativeDisplayFieldRows { retained[$0] }
        for (index, row) in [first, second].enumerated() {
            var target = ApplicationElements.Target(
                application: .current, launched: nil, element: AXUIElementCreateApplication(pid_t(30 + index)),
                scope: "window", role: kAXTextFieldRole,
                identity: .init(facts: .init(values: [kAXIdentifierAttribute: "cell-content"])))
            target.ancestors = [list, row]
            target.contextComplete = true
            sample.observe(target, actions: ["items": [["name": kAXPressAction]]]) { element in
                retained.first { CFEqual(element, $0.value) }?.key
            }
        }
        var edges: [[String: Any]] = [["property": "AXChildren", "source": "list", "state": "complete",
                                      "offset": 0, "total": 2, "targets": ["first", "second"]]]
        XCTAssertEqual(sample.check(&edges, withinBudget: { true }) { _, _ in [second] }, ["first"])
    }

    func testMembershipProbeResolvesOtherRowsIndependentlyOfTheirFieldShape() {
        let list = AXUIElementCreateApplication(10)
        let rows = (11...14).map { AXUIElementCreateApplication(pid_t($0)) }
        let retained = Dictionary(uniqueKeysWithValues: rows.enumerated().map { (String($0.offset), $0.element) })
        var sample = NativeDisplayFieldRows { retained[$0] }
        for i in 0..<3 {
            sample.observe(list: list, listRef: "list", rowRef: String(i),
                           identifier: i < 2 ? "shared" : "distinct")
        }
        var links: [[String: Any]] = [["property": "AXChildren", "source": "list", "state": "complete",
                                      "offset": 0, "total": 5, "targets": ["0", "1", "2", "3", "unknown"]]]
        var queries = 0
        XCTAssertEqual(sample.check(&links, withinBudget: { true }) { _, _ in
            queries += 1
            return Array(rows.prefix(2))
        }, ["2", "3"])
        XCTAssertEqual(queries, 1)
        XCTAssertEqual(links[0]["targets"] as? [String], ["0", "1", "unknown"])
    }

    func testRecycledFieldsAreGapsOnlyInTheirObservedRowList() {
        let list = AXUIElementCreateApplication(10), start = AXUIElementCreateApplication(11)
        let destination = AXUIElementCreateApplication(12), newStart = AXUIElementCreateApplication(13)
        let retained = ["old": start, "end": destination]
        var sample = NativeDisplayFieldRows { retained[$0] }
        sample.observe(list: list, listRef: "list", rowRef: "old", identifier: "repeated")
        sample.observe(list: list, listRef: "list", rowRef: "end", identifier: "repeated")
        let original: [String: Any] = ["property": "AXChildren", "source": "list", "state": "complete",
                                       "offset": 0, "total": 2, "targets": ["old", "end"]]
        var links = [original, ["property": "AXChildren", "source": "unrelated", "targets": ["sibling"]]]
        XCTAssertEqual(sample.check(&links, withinBudget: { true }) { _, _ in [newStart, destination] }, ["old"])
        XCTAssertEqual(links[0]["targets"] as? [String], ["end"])
        XCTAssertEqual(links[0]["unavailablePositions"] as? [Int], [0])
        XCTAssertEqual(links[0]["state"] as? String, "partial")
        XCTAssertEqual(links[1]["targets"] as? [String], ["sibling"])

        var shrinking = [original]
        XCTAssertEqual(sample.check(&shrinking, withinBudget: { true }) { _, _ in [destination] }, ["old"])
        XCTAssertEqual(shrinking[0]["unavailablePositions"] as? [Int], [0])
        var prefix = [original]
        XCTAssertTrue(sample.check(&prefix, withinBudget: { true }) { _, limit in
            Array(repeating: newStart, count: limit)
        }.isEmpty)
        for current: [AXUIElement]? in [[destination, start], nil] {
            var stable = [original]
            XCTAssertTrue(sample.check(&stable, withinBudget: { true }) { _, _ in current }.isEmpty)
            XCTAssertEqual(stable[0]["state"] as? String, "complete")
        }
        var expired = [original]
        XCTAssertTrue(sample.check(&expired, withinBudget: { false }) { _, _ in XCTFail("expired budget"); return nil }.isEmpty)
        var partial = [original.merging(["state": "partial"]) { _, new in new }]
        XCTAssertTrue(sample.check(&partial, withinBudget: { true }) { _, _ in XCTFail("incomplete list"); return nil }.isEmpty)
    }

    func testFieldsOfTheSameRowDoNotProveReusableSiblingRows() {
        let list = AXUIElementCreateApplication(10)
        var sample = NativeDisplayFieldRows { _ in XCTFail("no membership probe needed"); return nil }
        for _ in 0..<2 { sample.observe(list: list, listRef: "list", rowRef: "row", identifier: "same") }
        var edges: [[String: Any]] = [["property": "AXChildren", "source": "list", "state": "complete",
                                       "offset": 0, "total": 1, "targets": ["row"]]]
        XCTAssertTrue(sample.check(&edges, withinBudget: { true }) { _, _ in
            XCTFail("a single row needs no extra AX query")
            return nil
        }.isEmpty)
    }

    func testRetiredRowDoesNotPublishASecondRootOrRetainItsExclusiveFields() throws {
        let list = AXUIElementCreateApplication(10), old = AXUIElementCreateApplication(11)
        let neighbor = AXUIElementCreateApplication(12), replacement = AXUIElementCreateApplication(13)
        let retained = ["old": old, "neighbor": neighbor]
        var sample = NativeDisplayFieldRows { retained[$0] }
        sample.observe(list: list, listRef: "list", rowRef: "old", identifier: "reusable")
        sample.observe(list: list, listRef: "list", rowRef: "neighbor", identifier: "reusable")
        func children(_ source: String, _ targets: [String]) -> [String: Any] {
            ["source": source, "property": "AXChildren", "targets": targets, "state": "complete",
             "certainty": "confirmed", "offset": 0, "total": targets.count, "nativeType": "CFArray"]
        }
        let nativePage = children("declared", ["page-child"]).merging([
            "state": "partial", "offset": 2, "total": 5, "cursor": "original-page"
        ]) { _, new in new }
        var relations = [
            children("window", ["list"]), children("list", ["old", "neighbor"]),
            children("old", ["old-field", "shared", "focus"]), children("neighbor", ["shared"]),
            children("old-field", ["unread-child"]), nativePage,
            ["source": "shared", "property": "AXParent", "targets": ["old"], "state": "complete",
             "certainty": "confirmed", "offset": 0, "total": 1, "nativeType": "AXUIElement"]
        ]
        let removed = sample.check(&relations, withinBudget: { true }) { _, _ in [replacement, neighbor] }
        XCTAssertEqual(removed, ["old"])
        let roles = ["window": "AXWindow", "old-field": "AXTextField", "shared": "AXButton"]
        var nodes: [NativeCollectedObservation.Node] = ["window", "list", "old", "old-field", "neighbor",
            "shared", "focus", "declared", "independent"].map { id in
            .init(id: id, requested: ["AXRole", "AXTitle"], values: ["AXRole": roles[id] ?? "AXGroup", "AXTitle": id],
                  statuses: [:], actions: ["state": "complete", "items": [[String: Any]]()],
                  read: .record([:]), nativeReads: [:])
        }
        let focus = NativeObservationEncoding.value("AXUIElement", ["ref": "focus"])
        nodes[0].extra.append(.raw([
            "key": ["toolkit", "focused_read_seed"], "value": focus,
            "read": ["complete": true, "details": NativeObservationEncoding.details([
                "attribute": "AXFocusedUIElement", "source": "application", "state": "confirmed"
            ])]
        ]))
        let relationFields = ["AXChildren", "AXParent"]
        for node in nodes {
            for property in relationFields where !relations.contains(where: {
                $0["source"] as? String == node.id && $0["property"] as? String == property
            }) {
                relations.append(["source": node.id, "property": property, "targets": [String](),
                                  "state": "unsupported", "certainty": "unknown"])
            }
        }
        var unread: Set<String> = ["unread-child", "independent-unread"]
        NativeDisplayFieldRows.omitExclusiveBranches(
            removed, preserving: ["window", "focus"], nodes: &nodes, links: &relations, unread: &unread)
        let snapshot = NativeCollectedObservation(
            session: "session", surface: "surface", stamp: .init(id: "capture", startedAt: 1, completedAt: 2),
            roots: ["window"], nodes: nodes, relations: relations, requestedRelations: relationFields,
            unread: unread.sorted(),
            stopReasons: ["display field rows were replaced during collection"])
        let published = NativeObservationEncoding.publish(snapshot).record()
        let emitted = try XCTUnwrap(published["nodes"] as? [[String: Any]])
        let ids = Set(emitted.compactMap { $0["id"] as? String })
        XCTAssertEqual(ids, ["window", "list", "neighbor", "shared", "focus", "declared", "page-child", "independent",
                             "independent-unread"])
        XCTAssertEqual(relations[1]["unavailablePositions"] as? [Int], [0])
        XCTAssertEqual(relations.first { $0["source"] as? String == "declared" }?["cursor"] as? String, "original-page")
        let parent = try XCTUnwrap(relations.first {
            $0["property"] as? String == "AXParent" && $0["source"] as? String == "shared"
        })
        XCTAssertEqual(parent["state"] as? String, "partial")
        XCTAssertEqual(parent["unavailablePositions"] as? [Int], [0])
    }
}
