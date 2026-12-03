// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest

@testable import ComputerUseDriver

final class AXMessagingPendingMenuTests: XCTestCase {
    @MainActor func testFailedConfigurationNeverRecordsDispatchedInput() throws {
        var marks = 0
        XCTAssertThrowsError(try AXMessaging.preparePendingMenuProxy { configure in
            try configure()
            marks += 1
        } configure: {
            .invalidUIElement
        }) { XCTAssertTrue($0 is NativeRouteUnavailable) }
        XCTAssertEqual(marks, 0)
    }

    @MainActor func testMutationTimeoutReplacesFinalCheckProbeTimeout() throws {
        var timeout = AXMessaging.timeoutSeconds
        try AXMessaging.preparePendingMenuProxy { configure in
            timeout = 0.025
            try configure()
            XCTAssertEqual(timeout, 2)
        } configure: {
            XCTAssertEqual(timeout, 0.025)
            timeout = AXMessaging.timeoutSeconds
            return .success
        }
        XCTAssertEqual(timeout, 2)
    }

    @MainActor func testRefusedOriginalObjectCheckDoesNotConfigure() {
        struct Refused: Error {}
        XCTAssertThrowsError(
            try AXMessaging.preparePendingMenuProxy { _ in
                throw Refused()
            } configure: {
                XCTFail("Refused calls must never configure the action proxy")
                return .success
            }
        )
    }
}
