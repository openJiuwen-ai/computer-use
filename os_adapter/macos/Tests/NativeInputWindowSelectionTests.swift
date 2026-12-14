// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class NativeInputWindowSelectionTests: XCTestCase {
    func testConfirmedOwnerFollowsSheetWithoutQueryingFallbackWindows() {
        var fallbackReads = 0
        let result = WindowSelection.inputReceiver(
            focusedOwner: { "focused window" }, fallback: {
                fallbackReads += 1
                return ("AXMainWindow", "other window")
            }, attachedSheet: { window in
                XCTAssertEqual(window, "focused window")
                return "its sheet"
            }, same: ==)

        XCTAssertEqual(fallbackReads, 0)
        XCTAssertEqual(result.window, "its sheet")
        XCTAssertEqual(result.source, "AXFocusedUIElement/owning-window/attached-sheet")
    }

    func testMissingOwnerUsesFallbackAndItsOwnSheet() {
        var fallbackReads = 0
        let result = WindowSelection.inputReceiver(
            focusedOwner: { nil as String? }, fallback: {
                fallbackReads += 1
                return ("AXMainWindow", "main window")
            }, attachedSheet: { window in
                XCTAssertEqual(window, "main window")
                return "main sheet"
            }, same: ==)

        XCTAssertEqual(fallbackReads, 1)
        XCTAssertEqual(result.window, "main sheet")
        XCTAssertEqual(result.source, "AXMainWindow/attached-sheet")
    }

    func testMissingOwnerAndFallbackDoNotQueryASheet() {
        let result = WindowSelection.inputReceiver(
            focusedOwner: { nil as String? }, fallback: { nil }, attachedSheet: { window in
                XCTFail("No base window has a sheet to read")
                return window
            }, same: ==)

        XCTAssertNil(result.window)
        XCTAssertEqual(result.source, "none")
    }
}
