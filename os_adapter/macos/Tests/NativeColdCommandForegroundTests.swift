// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Darwin
import XCTest
@testable import ComputerUseDriver

final class NativeColdCommandForegroundTests: XCTestCase {
    func testUnrelatedForegroundSwitchAfterPreparationKeepsAddressedCommandEligible() {
        let original: pid_t = 21, target: pid_t = 35, other: pid_t = 48
        let prepare = NativeChromiumColdCommand.Foreground.preparing(original: original)
        let dispatch = NativeChromiumColdCommand.Foreground.dispatching

        XCTAssertTrue(prepare.accepts(original, target: target))
        XCTAssertFalse(prepare.accepts(other, target: target))
        XCTAssertTrue(dispatch.accepts(original, target: target))
        XCTAssertTrue(dispatch.accepts(other, target: target))
        for phase in [prepare, dispatch] {
            XCTAssertFalse(phase.accepts(target, target: target))
            XCTAssertFalse(phase.accepts(nil, target: target))
        }
    }
}
