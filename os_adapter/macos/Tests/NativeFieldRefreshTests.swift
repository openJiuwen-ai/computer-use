// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeFieldRefreshTests: XCTestCase {
    private typealias Refresh = NativeFieldRefresh
    private let id = "retained"
    private let title = kAXTitleAttribute
    private let scope = Refresh.Scope(session: "session", surface: "surface", root: "window", fields: ["AXTitle"])

    private func field(_ value: CFTypeRef, name: String = "AXTitle", index: Int? = 0) -> AXAttributeReader.Field {
        .init(name: name, value: value, status: .success, batchIndex: index, timedOut: false)
    }

    private func node(_ value: String, id: String = "retained") -> NativeCollectedObservation.Node {
        .init(
            id: id, requested: [title], values: [title: value, "settable.AXValue": true], statuses: [:],
            actions: ["state": "complete"], read: .batch(fields: [title], status: 0, queried: true),
            nativeReads: [title: .batch(0)], nativeValues: [title: .string(value)])
    }

    private func baseline(_ value: CFTypeRef, text: String = "label") -> Refresh.Baseline {
        var first = Refresh(scope: scope, previous: nil)
        XCTAssertNil(first.sample(id, index: 0, fields: [field(value)], selected: [title], remaining: 128))
        return first.finish([node(text)])
    }

    func testRevalidatesEveryRowAndOnlyMaterializesChangedOrInsertedFields() throws {
        var first = Refresh(scope: scope, previous: nil)
        let entries = ["first", "second", "removed"]
        for (i, key) in entries.enumerated() {
            XCTAssertNil(
                first.sample(key, index: i, fields: [field(key as CFString)], selected: [title], remaining: 32))
        }
        let base = first.finish(entries.map { node($0, id: $0) })
        var next = Refresh(scope: scope, previous: base)
        XCTAssertNil(
            next.sample("second", index: 0, fields: [field("changed" as CFString)], selected: [title], remaining: 32))
        let kept = try XCTUnwrap(
            next.sample("first", index: 1, fields: [field("first" as CFString)], selected: [title], remaining: 32))
        XCTAssertEqual(kept.values[title] as? String, "first")
        XCTAssertNil(kept.values["settable.AXValue"])
        XCTAssertEqual(kept.nativeValues[title]?.materialize()["data"] as? String, "first")
        XCTAssertNil(
            next.sample("new", index: 2, fields: [field("first" as CFString)], selected: [title], remaining: 32))
        let updated = next.finish([node("changed", id: "second"), node("first", id: "first"), node("first", id: "new")])
        var later = Refresh(scope: scope, previous: updated)
        XCTAssertNotNil(
            later.sample("second", index: 0, fields: [field("changed" as CFString)], selected: [title], remaining: 32))
        XCTAssertNil(
            later.sample("removed", index: 1, fields: [field("removed" as CFString)], selected: [title], remaining: 32))
    }

    func testCompleteRowsFromAPagedWindowCanRefreshWithoutReusingAnyRelationsOrCursor() throws {
        let firstIDs = (0..<32).map { "item-\($0)" }
        var initial = Refresh(scope: scope, previous: nil)
        for (i, key) in firstIDs.enumerated() {
            XCTAssertNil(
                initial.sample(key, index: i, fields: [field(key as CFString)], selected: [title], remaining: 512))
        }
        var window = NativeCollectedObservation(
            session: scope.session, surface: scope.surface, stamp: .init(id: "prior", startedAt: 2, completedAt: 4),
            roots: [scope.root], nodes: firstIDs.map { node($0, id: $0) },
            relations: [
                [
                    "property": kAXChildrenAttribute, "source": scope.root, "targets": firstIDs, "state": "partial",
                    "certainty": "confirmed", "cursor": "old", "offset": 0, "total": 38
                ]
            ], stopReasons: ["partial native relation: AXChildren"])
        let prefix = try XCTUnwrap(initial.finish(window: window))
        var live = Refresh(scope: scope, previous: prefix)
        XCTAssertNotNil(
            live.sample("item-15", index: 4, fields: [field("item-15" as CFString)], selected: [title], remaining: 100))
        XCTAssertNil(
            live.sample("item-16", index: 0, fields: [field("changed" as CFString)], selected: [title], remaining: 100))
        XCTAssertNil(
            live.sample("item-33", index: 3, fields: [field("item-5" as CFString)], selected: [title], remaining: 100))
        window.stopReasons.append("collection time budget")
        XCTAssertNil(initial.finish(window: window))
        window.stopReasons.removeLast()
        window.relations[0]["unavailablePositions"] = [2]
        XCTAssertNil(initial.finish(window: window))
        window.relations[0]["unavailablePositions"] = nil
        window.relations[0]["cursor"] = nil
        XCTAssertNil(initial.finish(window: window))
    }

    func testMovingControlRefreshesOnlyChangedSlotsAndRetainsItsNextCurrentPosition() throws {
        let label = kAXTitleAttribute, position = kAXPositionAttribute
        let selected: Set<String> = [label, position]
        let moving = Refresh.Scope(
            session: scope.session, surface: scope.surface, root: scope.root, fields: [label, position])
        func fields(_ y: Double) throws -> [AXAttributeReader.Field] {
            var point = CGPoint(x: 4, y: y)
            return [
                field("button" as CFString),
                field(try XCTUnwrap(AXValueCreate(.cgPoint, &point)), name: position, index: 1)
            ]
        }
        func record(_ y: Double) -> NativeCollectedObservation.Node {
            .init(
                id: id, requested: [label, position], values: [label: "button", position: ["x": 4, "y": y]],
                statuses: [:], actions: [:], read: .batch(fields: [label, position], status: 0, queried: true),
                nativeReads: [label: .batch(0), position: .batch(1)],
                nativeValues: [label: .string("button"), position: .point(4, y)])
        }
        var first = Refresh(scope: moving, previous: nil)
        XCTAssertNil(try first.sample(id, index: 0, fields: fields(0), selected: selected, remaining: 128))
        var scrolled = Refresh(scope: moving, previous: first.finish([record(0)]))
        let unchanged = try XCTUnwrap(
            scrolled.sample(id, index: 0, fields: fields(50), selected: selected, remaining: 128))
        XCTAssertEqual(unchanged.values[label] as? String, "button")
        XCTAssertNil(unchanged.values[position])
        XCTAssertNil(unchanged.nativeValues[position])
        XCTAssertNil(unchanged.reads[position])
        var next = Refresh(scope: moving, previous: scrolled.finish([record(50)]))
        let current = try XCTUnwrap(next.sample(id, index: 0, fields: fields(50), selected: selected, remaining: 128))
        guard case .point(4, 50) = current.nativeValues[position] else {
            return XCTFail("only the post-scroll geometry may survive")
        }
    }

    func testNoStaleProfileReferenceFailureOrPreviewToken() throws {
        let source = "label" as CFString
        let base = baseline(source)
        func matches(_ slot: AXAttributeReader.Field, _ other: Refresh.Scope? = nil, bytes: Int = 100) -> Bool {
            var update = Refresh(scope: other ?? scope, previous: base)
            return update.sample(id, index: 0, fields: [slot], selected: [title], remaining: bytes) != nil
        }
        XCTAssertTrue(matches(field(source)))
        XCTAssertFalse(matches(field(source), bytes: 4))
        XCTAssertFalse(matches(field(source, index: nil)))
        XCTAssertFalse(matches(field(source, index: 1)))
        XCTAssertFalse(
            matches(field(source), .init(session: "other", surface: "surface", root: "window", fields: [title])))
        XCTAssertFalse(
            matches(field(source), .init(session: "session", surface: "surface", root: "window", fields: [])))
        XCTAssertFalse(
            matches(field(source), .init(session: "session", surface: "other", root: "window", fields: [title])))
        XCTAssertFalse(
            matches(field(source), .init(session: "session", surface: "surface", root: "other", fields: [title])))
        XCTAssertFalse(matches(.init(name: title, value: source, status: .failure, batchIndex: 0, timedOut: false)))
        XCTAssertFalse(matches(.init(name: title, value: source, status: .success, batchIndex: 0, timedOut: true)))
        var first = Refresh(scope: scope, previous: nil)
        XCTAssertNil(first.sample(id, index: 0, fields: [field(source)], selected: [title], remaining: 32))
        var limited = node("lab")
        limited.statuses[title] = ["state": "truncated", "textRef": "old"]
        var next = Refresh(scope: scope, previous: first.finish([limited]))
        XCTAssertNil(next.sample(id, index: 0, fields: [field(source)], selected: [title], remaining: 32))
    }

    func testCanonicalEquivalenceOfProviderFieldNamesCannotChangeTheNativeKey() {
        let first = Refresh.Scope(session: "session", surface: "surface", root: "window", fields: ["AXé"])
        let next = Refresh.Scope(session: "session", surface: "surface", root: "window", fields: ["AXe\u{301}"])
        XCTAssertNotEqual(first, next)
    }

    func testPostWriteAndExplicitWindowReadsShareOnlyTheirIdenticalBatchFields() throws {
        let full = Refresh.Scope(
            session: scope.session, surface: scope.surface, root: scope.root,
            fields: [title, kAXSelectedTextRangeAttribute])
        let first = baseline("label" as CFString)
        let current = field("label" as CFString)
        var range = CFRange(location: 3, length: 1)
        let selection = try XCTUnwrap(AXValueCreate(.cfRange, &range))
        var explicit = Refresh(scope: full, previous: first)
        let row = explicit.sample(
            id, index: 0, fields: [current, field(selection, name: kAXSelectedTextRangeAttribute, index: nil)],
            selected: [title, kAXSelectedTextRangeAttribute], remaining: 100)
        XCTAssertEqual(row?.values[title] as? String, "label")
        XCTAssertNil(row?.values[kAXSelectedTextRangeAttribute])
        var differentBatch = Refresh(scope: full, previous: first)
        XCTAssertNil(
            differentBatch.sample(
                id, index: 0, fields: [current, field(selection, name: kAXSelectedTextRangeAttribute, index: 1)],
                selected: [title, kAXSelectedTextRangeAttribute], remaining: 100))
    }

    func testNativeIdentityUsesRawUnicodeTypeGeometryAndSlotState() throws {
        func matches(_ a: CFTypeRef, _ b: CFTypeRef) -> Bool {
            var update = Refresh(scope: scope, previous: baseline(a))
            return update.sample(id, index: 0, fields: [field(b)], selected: [title], remaining: 100) != nil
        }
        var left = CGPoint(x: -0.0, y: 42), right = CGPoint(x: 0, y: 42)
        let p = try XCTUnwrap(AXValueCreate(.cgPoint, &left))
        let q = try XCTUnwrap(AXValueCreate(.cgPoint, &right))
        XCTAssertTrue(matches(p, p))
        XCTAssertFalse(matches(p, q))
        XCTAssertFalse(matches("é" as CFString, "e\u{301}" as CFString))
        XCTAssertFalse(matches(NSNumber(value: 1), kCFBooleanTrue))
        XCTAssertFalse(matches(NSNumber(value: 1.0), NSNumber(value: 1)))
        XCTAssertFalse(matches(NSNumber(value: 0.0), NSNumber(value: -0.0)))
        var absent = AXError.noValue, unsupported = AXError.attributeUnsupported
        let missing = try XCTUnwrap(AXValueCreate(.axError, &absent))
        XCTAssertFalse(matches(missing, try XCTUnwrap(AXValueCreate(.axError, &unsupported))))
        let reference = AXUIElementCreateApplication(1001)
        XCTAssertFalse(matches(reference, reference))
        XCTAssertFalse(matches([reference] as CFArray, [reference] as CFArray))
        let large = String(repeating: "a", count: 16385) as CFString
        XCTAssertFalse(matches(large, large))
    }

    func testOnlyCurrentTypedEmptyChildrenAvoidTheCountAndKeepTheBatchAPI() throws {
        let source = AXUIElementCreateApplication(1000), child = AXUIElementCreateApplication(1001)
        var counts = 0, ranges = 0
        let reader = AXRelationReader(
            api: .init(
                count: { _, _ in
                    counts += 1
                    return (.success, 1)
                },
                range: { _, _, _ in
                    ranges += 1
                    return (.success, [child] as CFArray)
                }))
        func read(_ slot: AXAttributeReader.Field, limit: Int = 4) throws -> AXRelationReader.Page {
            let result = try reader.read(
                source, source: id, property: kAXChildrenAttribute, limit: limit, liveChildren: slot)
            guard case .page(let page) = result else { throw CancellationError() }
            return page
        }
        let empty = field([] as CFArray, name: kAXChildrenAttribute)
        let page = try read(empty)
        XCTAssertEqual(page.prefix, [])
        XCTAssertEqual(page.nativeAPI, "AXUIElementCopyMultipleAttributeValues")
        XCTAssertEqual(counts, 0)
        var status = AXError.noValue
        let missing = try XCTUnwrap(AXValueCreate(.axError, &status))
        let fallback = [
            field([child] as CFArray, name: kAXChildrenAttribute), field(missing, name: kAXChildrenAttribute),
            field("bad" as CFString, name: kAXChildrenAttribute), field([] as CFArray),
            field([] as CFArray, name: kAXChildrenAttribute, index: nil)
        ]
        for slot in fallback { XCTAssertEqual(try read(slot).prefix, [child]) }
        XCTAssertEqual(ranges, fallback.count)
        XCTAssertEqual(counts, fallback.count * 2)
        let result = try reader.read(
            source, source: id, property: kAXChildrenAttribute, limit: 4, liveChildren: empty, withinBudget: { false })
        guard case .failure = result else { return XCTFail("expiry must remain visible") }
    }
}
