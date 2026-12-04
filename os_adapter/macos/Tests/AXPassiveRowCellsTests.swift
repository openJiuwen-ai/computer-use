// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class AXPassiveRowCellsTests: XCTestCase {
    func testOffscreenViewBackedCellUsesItsOwningRowsVisibility() {
        let row = AXUIElementCreateApplication(501), cell = AXUIElementCreateApplication(502)
        func deferred(_ visible: Int?, backed: Bool = true, hasOwner: Bool = true, role: String = kAXCellRole) -> Bool {
            AXPassiveRowCells.isOffscreen(
                cell, role: role, visibleCount: { CFEqual($0, row) ? visible : nil },
                advertisesReveal: { _ in backed }, owningRow: { _ in hasOwner ? row : nil }, withinBudget: { true })
        }
        XCTAssertTrue(deferred(0))
        XCTAssertFalse(deferred(1))
        XCTAssertFalse(deferred(nil))
        XCTAssertFalse(deferred(0, backed: false))
        XCTAssertFalse(deferred(0, hasOwner: false))
        XCTAssertFalse(deferred(0, role: kAXGroupRole))
    }
}
