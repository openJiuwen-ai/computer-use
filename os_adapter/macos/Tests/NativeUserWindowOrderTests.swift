// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeUserWindowOrderTests: XCTestCase {
    func testFinalWindowSampleStillContainsOnlyTheProvedPopup() {
        let owner: pid_t = 431
        let layer = Int(CGWindowLevelForKey(.popUpMenuWindow))
        func row(_ id: CGWindowID, _ pid: pid_t, _ layer: Int) -> [String: Any] {
            [kCGWindowNumber as String: id, kCGWindowOwnerPID as String: pid, kCGWindowLayer as String: layer]
        }

        let regular = row(19350, 828, 0)
        let popup = row(24135, owner, layer)
        let observed = [regular, popup]
        XCTAssertTrue(NativeUserWindowOrder.retainsPhysicalPopup(pid: owner, from: observed, in: observed))
        for latest in [
            [regular],
            [regular, row(24136, owner, layer)],
            [regular, row(24135, owner + 1, layer)],
            [regular, row(24135, owner, 0)],
            [regular, popup, row(24136, owner, layer)],
        ] {
            XCTAssertFalse(NativeUserWindowOrder.retainsPhysicalPopup(pid: owner, from: observed, in: latest))
        }
    }
}
