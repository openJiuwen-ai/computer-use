// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeObservationClockTests: XCTestCase {
    func testCatalogueKeepsElapsedTimeAcrossBackwardWallClockCorrection() throws {
        // Simulate a VM whose previous UTC reading was ahead of the
        // corrected host clock, without changing the machine's time.
        let anchor = CaptureClock(wall: Date().timeIntervalSince1970.rounded() + 60, uptime: 900)
        var uptime = 901.0
        let directory = NativeDirectory(state: NativeDesktopState(), session: "test",
            windowServices: .init(observationTime: { anchor.milliseconds(at: uptime) }))
        let reply = directory.windowCatalogue(appName: "Test") {
            uptime += 0.125
            return ([], [])
        }
        let stamp = try XCTUnwrap(reply["observed"] as? [String: Any])
        let start = try XCTUnwrap(stamp["startedAt"] as? Int64)
        let end = try XCTUnwrap(stamp["completedAt"] as? Int64)
        XCTAssertEqual(end - start, 125)
    }
}
