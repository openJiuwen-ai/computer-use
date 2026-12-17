// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeWindowMembershipTests: XCTestCase {
    private let window = AXUIElementCreateApplication(9231)
    private let sheet = AXUIElementCreateApplication(9232)
    private let first = AXUIElementCreateApplication(9233)
    private let second = AXUIElementCreateApplication(9234)
    private let keys = [kAXTopLevelUIElementAttribute, kAXWindowAttribute, kAXParentAttribute]

    func testOnlyAncestorsOfASingleLinkedSelectionCanGroupTheThreeRelations() {
        var links = WindowGeometry.MembershipLinks()
        let never: (AXUIElement, [String]) -> (AXError, CFArray?) = { _, _ in
            XCTFail("unresolved, conflicting or unscoped membership")
            return (.failure, nil)
        }
        XCTAssertTrue(links.sample(first, selected: nil, linked: [window], batch: never).isEmpty)
        for observed in [[], [sheet], [window, sheet]] {
            XCTAssertTrue(links.sample(first, selected: window, linked: observed, batch: never).isEmpty)
        }
        var requested = [AXUIElement]()
        for node in [first, second, first] {
            let row = links.sample(node, selected: window, linked: [window]) { element, names in
                XCTAssertEqual(names, self.keys)
                requested.append(element)
                return (.success, [self.window, self.window, self.second] as CFArray)
            }
            XCTAssertEqual(row.count, 3)
            XCTAssertEqual(row[kAXParentAttribute], second)
        }
        XCTAssertEqual(requested, [first, second, first])
    }

    func testChangedWindowOrSheetIsNeverReplacedWithAnEarlierLink() {
        var links = WindowGeometry.MembershipLinks()
        let row = links.sample(first, selected: window, linked: [window]) { _, _ in
            (.success, [self.sheet, self.window, self.second] as CFArray)
        }
        XCTAssertEqual(row[kAXTopLevelUIElementAttribute], sheet)
        XCTAssertEqual(row[kAXWindowAttribute], window)
        XCTAssertEqual(row[kAXParentAttribute], second)
    }

    func testMissingSlotsUseSingleReadsAndBrokenBatchesAreNotRetriedUpTheChain() {
        let incomplete: [(AXError, CFArray?)] = [
            (.attributeUnsupported, nil), (.cannotComplete, nil), (.success, nil), (.success, [window] as CFArray),
            (.success, [NSNull(), NSNull(), NSNull()] as CFArray),
        ]
        for answer in incomplete {
            var links = WindowGeometry.MembershipLinks(), calls = 0
            for node in [first, second] {
                let row = links.sample(node, selected: window, linked: [window]) { _, _ in
                    calls += 1
                    return answer
                }
                XCTAssertTrue(row.isEmpty)
            }
            XCTAssertEqual(calls, 1)
        }
        var links = WindowGeometry.MembershipLinks()
        let row = links.sample(first, selected: window, linked: [window]) { _, _ in
            (.success, [self.sheet, "not an AX element", self.second] as CFArray)
        }
        XCTAssertEqual(row[kAXTopLevelUIElementAttribute], sheet)
        XCTAssertNil(row[kAXWindowAttribute])
        XCTAssertEqual(row[kAXParentAttribute], second)
    }
}
