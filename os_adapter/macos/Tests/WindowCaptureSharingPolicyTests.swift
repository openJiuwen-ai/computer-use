// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class WindowCaptureSharingPolicyTests: XCTestCase {
    @MainActor func testDedicatedScreenshotReadsPixelsWithoutRetainingAWindowSharingIndicator() async throws {
        for retainIndicator in [false, true] {
            var included = 0
            var captures = 0
            let pixels = try await WindowCaptureJoin.run(retainWindowIndicator: retainIndicator, check: {},
                include: { included += 1 }, pixels: { captures += 1; return 470 })
            XCTAssertEqual(captures, 1)
            XCTAssertEqual(pixels, 470)
            XCTAssertEqual(included, retainIndicator ? 1 : 0)
        }
    }

    @MainActor func testDedicatedScreenshotPreservesRevocationAndNativeCaptureFailure() async {
        for denied in [true, false] {
            var captured = false
            do {
                _ = try await WindowCaptureJoin.run(retainWindowIndicator: false, check: {
                    if captured { throw DriverError("session revoked during capture", code: .desktopUnavailable) }
                }, include: { XCTFail("dedicated snapshot started an auxiliary stream") }, pixels: {
                    captured = true
                    if denied { throw DriverError("ScreenCaptureKit denied pixels", code: .permissionRequired) }
                    return 470
                })
                XCTFail("revoked or denied snapshot was published")
            } catch let error as DriverError {
                XCTAssertEqual(error.code, denied ? .permissionRequired : .desktopUnavailable)
            } catch { XCTFail("unexpected capture error \(error)") }
        }
    }
}
