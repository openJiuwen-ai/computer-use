// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class NativeGlobalClickExposureTests: XCTestCase {
    func testShowWindowNeedsAnExplicitGlobalRequest() throws {
        let input: [String: Any] = ["kind": "showWindow", "globalInput": true, "parameters": ["window": [:]]]
        XCTAssertEqual(try NativeIntent(input, mode: "write").kind, "showWindow")
        XCTAssertThrowsError(try NativeIntent(input, mode: "read"))
        XCTAssertThrowsError(try NativeIntent(["kind": "showWindow", "parameters": [:]], mode: "write"))
    }

    func testExposureReportsOnlyTheIdentityReturnedAtThisPoint() {
        XCTAssertEqual(NativeGlobalClickTarget.Exposure(window: 2, hit: 2), .target)
        XCTAssertEqual(NativeGlobalClickTarget.Exposure(window: 2, hit: 7), .otherWindow(7))
        XCTAssertEqual(NativeGlobalClickTarget.Exposure(window: 2, hit: nil), .unresolved)
        XCTAssertNotEqual(NativeGlobalClickTarget.Exposure.target.failure, NativeGlobalClickTarget.Exposure.unresolved.failure)
        XCTAssertTrue(NativeGlobalClickTarget.Exposure.otherWindow(7).failure.contains("7"))
    }
}
