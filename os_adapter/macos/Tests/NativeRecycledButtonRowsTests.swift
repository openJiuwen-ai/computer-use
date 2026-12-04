// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeRecycledButtonRowsTests: XCTestCase {
    @MainActor private struct Fixture {
        let list = AXUIElementCreateApplication(10)
        let first = AXUIElementCreateApplication(11)
        let second = AXUIElementCreateApplication(12)
        let oldButton = AXUIElementCreateApplication(13)
        let nextButton = AXUIElementCreateApplication(14)
        let replacement = AXUIElementCreateApplication(15)

        func link(_ source: String, _ targets: [String]) -> [String: Any] {
            ["source": source, "property": "AXChildren", "targets": targets, "state": "complete",
             "certainty": "confirmed", "offset": 0, "total": targets.count]
        }

        var observed: [[String: Any]] {
            [link("list", ["first", "second"]), link("first", ["old"]), link("second", ["next"])]
        }

        func sample(repeated: Bool = true) -> NativeRecycledButtonRows {
            var sample = NativeRecycledButtonRows()
            sample.observe(.init(list: list, listRef: "list", parentRef: "editor-panel", row: first, rowRef: "first",
                                 rowIdentifier: "virtual-row", button: oldButton, buttonRef: "old",
                                 buttonIdentifier: "button-content"))
            sample.observe(.init(list: list, listRef: "list", parentRef: "editor-panel", row: second, rowRef: "second",
                                 rowIdentifier: repeated ? "virtual-row" : "other", button: nextButton,
                                 buttonRef: "next", buttonIdentifier: "button-content"))
            return sample
        }

        func reference(_ value: AXUIElement) -> String? {
            if CFEqual(value, first) { return "first" }
            if CFEqual(value, second) { return "second" }
            return nil
        }
    }

    func testReorderedRowsWithReplacedButtonConfirmOneFreshCapture() throws {
        let f = Fixture(), sample = f.sample()
        let candidate = try XCTUnwrap(sample.candidate(editorParent: "editor-panel", links: f.observed))
        var calls = [AXUIElement]()
        let change = try XCTUnwrap(NativeRecycledButtonRows.check(candidate, reference: f.reference) { element, limit in
            XCTAssertEqual(limit, CFEqual(element, f.list) ? 3 : 129)
            calls.append(element)
            return CFEqual(element, f.list) ? [f.second, f.first] : [f.replacement]
        })
        XCTAssertEqual(calls, [f.list, f.first, f.list])
        XCTAssertEqual(change.buttonRef, "old")
        XCTAssertTrue(change.confirms([f.link("list", ["second", "first"]), f.link("first", ["new"])]))
        XCTAssertFalse(change.confirms(f.observed))
        XCTAssertFalse(change.confirms([f.link("list", ["second", "first"]), f.link("first", ["old"])]))
        XCTAssertFalse(change.confirms([f.link("list", ["second", "first"])]))

        var fallback = f.observed
        change.omit(from: &fallback)
        XCTAssertEqual(fallback[0]["targets"] as? [String], ["first", "second"])
        XCTAssertEqual(fallback[1]["state"] as? String, "partial")
        XCTAssertEqual(fallback[1]["unavailablePositions"] as? [Int], [0])
        XCTAssertEqual(fallback[1]["targets"] as? [String], [])
        XCTAssertEqual(fallback[2]["targets"] as? [String], ["next"])
    }

    func testStableOrderNeedsOnlyOneProbeAndReorderingAloneKeepsButton() throws {
        let f = Fixture(), sample = f.sample()
        let candidate = try XCTUnwrap(sample.candidate(editorParent: "editor-panel", links: f.observed))
        var calls = 0
        XCTAssertNil(NativeRecycledButtonRows.check(candidate, reference: f.reference) { _, _ in
            calls += 1
            return [f.first, f.second]
        })
        XCTAssertEqual(calls, 1)

        calls = 0
        XCTAssertNil(NativeRecycledButtonRows.check(candidate, reference: f.reference) { element, _ in
            calls += 1
            return CFEqual(element, f.list) ? [f.second, f.first] : [f.oldButton]
        })
        XCTAssertEqual(calls, 2)
    }

    func testDecoratedRowKeepsItsOtherMembersWhenOneResultButtonLeaves() throws {
        let f = Fixture()
        let captured = [f.link("list", ["first", "second"]), f.link("first", ["label", "old", "badge"]),
                        f.link("second", ["next"])]
        let candidate = try XCTUnwrap(f.sample().candidate(editorParent: "editor-panel", links: captured))
        let live = [AXUIElementCreateApplication(20), f.replacement, AXUIElementCreateApplication(21)]
        let change = try XCTUnwrap(NativeRecycledButtonRows.check(candidate, reference: f.reference) { node, limit in
            let result = CFEqual(node, f.list) ? [f.second, f.first] : live
            return Array(result.prefix(limit))
        })
        var links = captured
        change.omit(from: &links)
        XCTAssertEqual(links[1]["targets"] as? [String], ["label", "badge"])
        XCTAssertEqual(links[1]["unavailablePositions"] as? [Int], [1])
        XCTAssertEqual(links[1]["inspectedCount"] as? Int, 3)
        XCTAssertEqual(links[2]["targets"] as? [String], ["next"])
    }

    func testCompleteListWithMoreThanSixteenRowsIsEligibleWithoutProbingEveryRow() throws {
        let f = Fixture()
        let names = ["first", "second"] + (3...17).map(String.init)
        let captured = [f.link("list", names), f.link("first", ["old"]), f.link("second", ["next"])]
        let candidate = try XCTUnwrap(f.sample().candidate(editorParent: "editor-panel", links: captured))
        let rows = [f.first, f.second] + (3...17).map { AXUIElementCreateApplication(pid_t(100 + $0)) }
        var calls = 0
        XCTAssertNil(NativeRecycledButtonRows.check(candidate, reference: { node in
            rows.firstIndex(where: { CFEqual($0, node) }).map { names[$0] }
        }) { _, _ in calls += 1; return rows })
        XCTAssertEqual(calls, 1)
    }

    func testIncompleteOrMovingWitnessDoesNotDiscardTheOriginalButton() throws {
        let f = Fixture(), sample = f.sample()
        let candidate = try XCTUnwrap(sample.candidate(editorParent: "editor-panel", links: f.observed))
        for current: [AXUIElement]? in [nil, [f.replacement, f.second], [f.second]] {
            XCTAssertNil(NativeRecycledButtonRows.check(candidate, reference: f.reference) { _, _ in current })
        }
        var calls = 0
        XCTAssertNil(NativeRecycledButtonRows.check(candidate, reference: f.reference) { _, _ in
            calls += 1
            if calls == 1 { return [f.second, f.first] }
            return calls == 2 ? [f.replacement] : [f.first, f.second]
        })
    }

    func testDeferredProbeCanConfirmAReplacementWithoutRowReordering() throws {
        let f = Fixture()
        let candidate = try XCTUnwrap(f.sample().candidate(editorParent: "editor-panel", links: f.observed))
        var calls = [AXUIElement]()
        let change = try XCTUnwrap(NativeRecycledButtonRows.check(
            candidate, reference: f.reference, probeUnmoved: true
        ) { element, _ in
            calls.append(element)
            return CFEqual(element, f.list) ? [f.first, f.second] : [f.replacement]
        })
        XCTAssertEqual(calls, [f.list, f.first, f.list])
        XCTAssertTrue(change.confirms([f.link("list", ["first", "second"]), f.link("first", ["new"])]))
        XCTAssertFalse(change.confirms(f.observed))
    }

    func testUsesObservedLayoutRowsThatAreNotInputBoundaries() throws {
        let f = Fixture(), parent = AXUIElementCreateApplication(16), window = AXUIElementCreateApplication(17)
        var sample = NativeRecycledButtonRows()
        for (row, button, buttonRef) in [(f.first, f.oldButton, "old"), (f.second, f.nextButton, "next")] {
            var target = ApplicationElements.Target(
                application: .current, launched: nil, element: button, scope: "window", role: kAXButtonRole,
                identity: .init(facts: .init(values: [kAXIdentifierAttribute: "button-content"]))
            )
            target.ancestors = [window, parent, f.list, row]
            target.contextComplete = true
            XCTAssertTrue(target.context.isEmpty)
            sample.observe(target, buttonRef: buttonRef, editorParent: "editor-panel", reference: { element in
                if CFEqual(element, parent) { return "editor-panel" }
                if CFEqual(element, f.list) { return "list" }
                return f.reference(element)
            }, identifier: { _ in "virtual-row" })
        }
        let candidate = try XCTUnwrap(sample.candidate(editorParent: "editor-panel", links: f.observed))
        let change = NativeRecycledButtonRows.check(candidate, reference: f.reference) {
            element, _ in CFEqual(element, f.list) ? [f.second, f.first] : [f.replacement]
        }
        XCTAssertEqual(change?.buttonRef, "old")
    }

    func testUnrelatedRowsDoNotSpendTheFocusedResultProbe() {
        let f = Fixture()
        for (sample, editor) in [(f.sample(), "other-editor"), (f.sample(repeated: false), "editor-panel")] {
            XCTAssertNil(sample.candidate(editorParent: editor, links: f.observed))
        }
    }
}
