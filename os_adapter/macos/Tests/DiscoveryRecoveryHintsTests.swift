// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class DiscoveryRecoveryHintsTests: XCTestCase {
    @MainActor func testExpiredReferencesKeepTheCallerOnTheOriginalComputer() {
        XCTAssertThrowsError(try AppSelections().entry("missing")) { error in
            let hint = (error as? DriverError)?.next ?? ""
            XCTAssertTrue(hint.contains("same Computer"), hint)
            XCTAssertTrue(hint.contains("read(window="), hint)
        }
        XCTAssertThrowsError(try ApplicationDiscovery().locate("instance:missing")) { error in
            let hint = (error as? DriverError)?.next ?? ""
            XCTAssertTrue(hint.contains("same Computer"), hint)
        }
    }
}
