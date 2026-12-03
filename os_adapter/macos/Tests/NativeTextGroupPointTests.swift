// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest

@testable import ComputerUseDriver

final class NativeTextGroupPointTests: XCTestCase {
    let group = CGRect(x: 955, y: 424, width: 99, height: 20)
    let parts = [
        CGRect(x: 955, y: 425, width: 30, height: 18), CGRect(x: 985, y: 425, width: 9, height: 18),
        CGRect(x: 993, y: 425, width: 61, height: 18)
    ]

    func testObservedDirectCaptionIsAnEligibleOriginalGroupClick() throws {
        let choice = try XCTUnwrap(NativeTextGroupPoint.choose(group: group, visible: group, frames: parts))
        XCTAssertEqual(choice.index, 2)
        XCTAssertEqual(choice.point, CGPoint(x: 1023.5, y: 434))
        XCTAssertTrue(
            NativeTextGroupPoint.matches(point: choice.point, visible: group, frames: parts, index: 2, hitMatches: true)
        )
    }

    func testOnlyTheAddressedGroupsNoninteractiveDirectTextParticipates() {
        let names = ["prefix", "separator", "caption"]
        let all = Dictionary(uniqueKeysWithValues: zip(names, parts))
        func runs(
            children: [String], owner: String = "row", interactive: Set<String> = [], wrongOwner: String? = nil,
            nested: String? = nil, otherWindow: String? = nil
        ) -> [CGRect]? {
            NativeTextGroupPoint.directTextFrames(
                owner: owner, nodes: children, same: ==, isStaticLeaf: { all[$0] != nil && $0 != nested },
                parent: { $0 == wrongOwner ? "sibling" : "row" },
                passiveInWindow: { !interactive.contains($0) && $0 != otherWindow }, frame: { all[$0] })
        }
        XCTAssertEqual(runs(children: names), parts)
        XCTAssertNil(runs(children: names, interactive: ["caption"]))
        XCTAssertNil(runs(children: names, interactive: ["row"]))
        XCTAssertNil(runs(children: names, wrongOwner: "caption"))
        XCTAssertNil(runs(children: names, nested: "caption"))
        XCTAssertNil(runs(children: names, otherWindow: "caption"))
        XCTAssertNil(runs(children: ["row", "other command"], owner: "suggestions"))
        XCTAssertNil(runs(children: []))
    }

    func testNativeOfferRetainsOriginalPointerDeliveryOnly() {
        let owner = AXUIElementCreateApplication(100)
        let leaf = AXUIElementCreateApplication(101)
        let window = AXUIElementCreateApplication(102)
        let point = NativeTextGroupPoint(
            owner: owner, leaf: leaf, window: window, windowID: 6819, point: CGPoint(x: 1023.5, y: 434))
        var a = NativeClickContract(
            routeFamily: "macos.windowDirected.v1", delivery: .windowDirected, admission: .ready, reason: nil,
            preparationOptions: [])
        a.pointerRequirement = .addressedWindow
        a.textGroupPoint = point
        XCTAssertTrue(a.permitsElementPointer(hasActuator: false))
        XCTAssertFalse(a.permitsElementPointer(hasActuator: true))
        var b = a
        b.textGroupPoint = NativeTextGroupPoint(
            owner: owner, leaf: owner, window: window, windowID: 6819, point: point.point)
        XCTAssertNotEqual(a, b)
        b = a
        b.textGroupPoint = NativeTextGroupPoint(owner: owner, leaf: leaf, window: window, windowID: 6819, point: .zero)
        XCTAssertNotEqual(a, b)
    }

    func testTwentyFiveTextRunsAreReadCompletelyInBoundedPages() throws {
        var requests = [(Int, Int)]()
        let nodes = try XCTUnwrap(
            NativeTextGroupPoint.completeChildren(
                count: { 25 },
                page: { start, limit in
                    requests.append((start, limit))
                    return Array(start..<min(start + limit, 25))
                }, canContinue: { true }))
        XCTAssertEqual(nodes, Array(0..<25))
        XCTAssertGreaterThan(requests.count, 1)
        XCTAssertLessThan(requests.map { $0.1 }.max()!, 25)
    }

    func testPartialChangedAndExpiredGroupsCannotGrantTextPoint() {
        func read(total: @escaping () -> Int?, page: @escaping (Int, Int) -> [Int]?, current: @escaping () -> Bool)
            -> [Int]?
        { NativeTextGroupPoint.completeChildren(count: total, page: page, canContinue: current) }
        XCTAssertNil(read(total: { 25 }, page: { start, limit in Array(start..<start + limit - 1) }, current: { true }))
        var countReads = 0
        XCTAssertNil(
            read(
                total: {
                    countReads += 1
                    return countReads == 1 ? 25 : 26
                }, page: { start, limit in Array(start..<start + limit) }, current: { true }))
        var pages = 0
        XCTAssertNil(
            read(
                total: { 25 },
                page: { start, limit in
                    pages += 1
                    return Array(start..<start + limit)
                }, current: { pages == 0 }))
    }

    func testConflictingReplyClippingAndSecondLine() throws {
        XCTAssertFalse(
            NativeTextGroupPoint.matches(
                point: CGPoint(x: 959, y: 434), visible: group, frames: parts, index: 2, hitMatches: true))
        XCTAssertFalse(
            NativeTextGroupPoint.matches(
                point: CGPoint(x: 1023.5, y: 434), visible: group, frames: parts, index: 2, hitMatches: false))
        XCTAssertFalse(
            NativeTextGroupPoint.matches(
                point: CGPoint(x: 1023.5, y: 434), visible: group,
                frames: [parts[0], parts[1], parts[2].offsetBy(dx: 80, dy: 0)], index: 2, hitMatches: true))
        XCTAssertNil(
            NativeTextGroupPoint.choose(
                group: group.union(group.offsetBy(dx: 0, dy: 22)), visible: group,
                frames: parts + [parts[2].offsetBy(dx: 0, dy: 22)]))
        let visible = CGRect(x: 1029, y: 425, width: 11, height: 18)
        let clipped = try XCTUnwrap(NativeTextGroupPoint.choose(group: group, visible: visible, frames: parts))
        XCTAssertEqual(clipped.point, CGPoint(x: 1034.5, y: 434))
        XCTAssertFalse(
            NativeTextGroupPoint.matches(
                point: clipped.point, visible: visible.offsetBy(dx: 45, dy: 0), frames: parts, index: 2,
                hitMatches: true))
    }

}
