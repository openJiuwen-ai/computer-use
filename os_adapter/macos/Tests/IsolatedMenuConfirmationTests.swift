// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class IsolatedMenuConfirmationTests: XCTestCase {
    @MainActor func testDeliveredWebMenuRevealsExpandedAfterReadOnlyProviderRefresh() async throws {
        var time = 0.0, refreshes = 0, accessible = false
        let confirmed = try await IsolatedClickAction.confirmMenu(until: 0.5, check: {}, presented: { accessible },
            refresh: { refreshes += 1 }, now: { time }, pause: {
                time += 0.015
                accessible = refreshes > 0 // renderer publishes the previously completed DOM change
            })
        XCTAssertTrue(confirmed)
        XCTAssertEqual(refreshes, 1)
    }

    @MainActor func testPresentedMenuNeedsNoRefreshAndUnobservedMenuStaysUnconfirmed() async throws {
        var time = 0.0, refreshes = 0
        for presented in [true, false] {
            let confirmed = try await IsolatedClickAction.confirmMenu(until: 0.25, check: {}, presented: { presented },
                refresh: { refreshes += 1 }, now: { time }, pause: { time += 0.025 })
            XCTAssertEqual(confirmed, presented)
            XCTAssertEqual(refreshes, presented ? 0 : 1)
        }
    }
}
