// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeOpenPanelTests: XCTestCase {
    func testOpaqueHandleCannotNameAFileOrOverrideCancel() async throws {
        let handoff = NativeOpenPanel()
        for input in [["ticket": "unknown"], ["ticket": "unknown", "path": "file"], ["selector": "CancelButton"]] {
            XCTAssertThrowsError(try handoff.observe(input))
            do {
                _ = try await handoff.cancel(input) { XCTFail("must not reach the native press") }
                XCTFail("an unprepared ticket cannot be consumed")
            } catch is DriverError {}
        }
    }

    func testMatchingRequiresBothExactElements() {
        let a = AXUIElementCreateApplication(1701)
        let b = AXUIElementCreateApplication(1702)
        let c = AXUIElementCreateApplication(1703)
        let target = NativeOpenPanel.Match(sheet: a, button: b)
        XCTAssertTrue(target.matches(.init(sheet: a, button: b)))
        XCTAssertFalse(target.matches(.init(sheet: c, button: b)))
        XCTAssertFalse(target.matches(.init(sheet: a, button: c)))
    }
}
