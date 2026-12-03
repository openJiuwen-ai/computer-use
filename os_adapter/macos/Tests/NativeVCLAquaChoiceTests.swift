// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class NativeVCLAquaChoiceTests: XCTestCase {
    @MainActor func testOneCloseCommitsTheExactPendingChoice() throws {
        for alreadySelected in [false, true] {
            var steps: [String] = []
            var selected = alreadySelected
            try NativeVCLAquaChoice.commit(
                alreadySelected: alreadySelected,
                select: {
                    steps.append("select")
                    selected = true
                },
                retainsChoice: {
                    steps.append("recheck")
                    return selected
                },
                close: { steps.append("close") })
            XCTAssertEqual(steps, alreadySelected ? ["recheck", "close"] : ["select", "recheck", "close"])
        }
    }

    @MainActor func testClosedPopupAfterTheSetterHasPartialEffectWithoutAnotherWrite() {
        var writes = 0
        XCTAssertThrowsError(try NativeVCLAquaChoice.commit(
            alreadySelected: false,
            select: { writes += 1 },
            retainsChoice: { false },
            close: { XCTFail("A vanished popup may not reopen to complete the click") })) { error in
                XCTAssertEqual((error as? DriverError)?.effect, .partial)
        }
        XCTAssertEqual(writes, 1)
    }

    @MainActor func testUnknownSetterResultDoesNotTryTheToggle() {
        XCTAssertThrowsError(try NativeVCLAquaChoice.commit(
            alreadySelected: false,
            select: { throw DriverError("setter result unavailable", code: .executionUnknown, effect: .possible) },
            retainsChoice: {
                XCTFail("An uncertain setter does not authorize a second write")
                return false
            },
            close: { XCTFail("An uncertain setter must stop the route") })) { error in
                XCTAssertEqual((error as? DriverError)?.effect, .possible)
        }
    }
}
