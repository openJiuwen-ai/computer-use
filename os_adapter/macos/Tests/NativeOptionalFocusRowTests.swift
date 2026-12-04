// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeOptionalFocusRowTests: XCTestCase {
    @MainActor func testInvalidRetainedRowOnlyWithdrawsRouteAfterOriginalRevalidation() {
        let expired = DriverError("selected row expired", code: .staleTarget)
        var originalChecks = 0
        XCTAssertThrowsError(try NativeScopeResolver.checkOptionalFocusRow(
            resolveRow: { throw expired }, rowRole: { .invalid }, revalidateOriginal: { originalChecks += 1 }
        )) { error in
            XCTAssertTrue(error is NativeRouteUnavailable)
        }
        XCTAssertEqual(originalChecks, 1)
    }

    @MainActor func testOriginalFailureIsPreservedAfterSelectedRowExpires() {
        let expired = DriverError("selected row expired", code: .staleTarget)
        for code: FailureCode in [.staleTarget, .blockedByModal, .observationIncomplete] {
            let original = DriverError("original target failed verification", code: code)
            XCTAssertThrowsError(try NativeScopeResolver.checkOptionalFocusRow(
                resolveRow: { throw expired }, rowRole: { .invalid }, revalidateOriginal: { throw original }
            )) { error in
                XCTAssertEqual((error as? DriverError)?.description, original.description)
                XCTAssertEqual((error as? DriverError)?.code, code)
            }
        }
    }

    @MainActor func testLiveRowAndInconclusiveRowDoNotWithdrawRoute() {
        XCTAssertNoThrow(try NativeScopeResolver.checkOptionalFocusRow(
            resolveRow: {},
            rowRole: { XCTFail("resolved row must not be probed"); return .invalid },
            revalidateOriginal: { XCTFail("resolved row needs no retirement check") }
        ))
        let stale = DriverError("selected row identity changed", code: .staleTarget)
        XCTAssertThrowsError(try NativeScopeResolver.checkOptionalFocusRow(
            resolveRow: { throw stale }, rowRole: { .unavailable(.cannotComplete) },
            revalidateOriginal: { XCTFail("untested row lifetime cannot withdraw the route") }
        )) { error in
            XCTAssertEqual((error as? DriverError)?.description, stale.description)
        }
    }
}
