// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeWindowPresentationTests: XCTestCase {
    func testFocusedWindowBehindAnotherApplicationNeedsRaising() {
        func row(_ id: CGWindowID, _ pid: pid_t, x: CGFloat = 0, layer: Int = 0,
                 alpha: Double = 1) -> [String: Any] {
            let bounds = CGRect(x: x, y: 0, width: 120, height: 90)
            return [kCGWindowNumber as String: id, kCGWindowOwnerPID as String: pid,
                    kCGWindowBounds as String: bounds.dictionaryRepresentation,
                    kCGWindowLayer as String: layer, kCGWindowAlpha as String: alpha]
        }
        let target = row(20, 200), other = row(10, 100)
        func presented(_ rows: [[String: Any]]) -> Bool {
            NativeForegroundWindow.presented(20, in: rows)
        }

        XCTAssertFalse(presented([other, target]))
        XCTAssertFalse(presented([row(11, 100, x: 60), target]))
        XCTAssertFalse(presented([other]))
        XCTAssertTrue(presented([target, other]))
        XCTAssertTrue(presented([row(12, 200), target]))
        XCTAssertTrue(presented([row(13, 100, layer: 3), target]))
        XCTAssertTrue(presented([row(14, 100, x: 130), target]))
        XCTAssertTrue(presented([row(15, 100, alpha: 0), target]))
        XCTAssertTrue(presented([[kCGWindowNumber as String: 20]]))
    }
}
