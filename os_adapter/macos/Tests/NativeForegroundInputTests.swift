// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class NativeForegroundInputTests: XCTestCase {
    private let locator: [String: Any] = [
        "target": ["session": "s", "instance": "i", "rootWindow": "w", "surface": "w",
                   "node": "n", "capture": NSNull()] as [String: Any], "point": NSNull()
    ]

    func testForegroundOnlyCommandsRequireBoundTarget() throws {
        for kind in ["replace", "focus", "openMenu", "action"] {
            var args = [String: Any]()
            if kind == "replace" { args["text"] = "" }
            if kind == "action" { args["action"] = "AXPress" }
            func intent() throws -> NativeIntent {
                try NativeIntent(["kind": kind, "parameters": args, "globalInput": true], mode: "write")
            }
            XCTAssertThrowsError(try intent())
            args["windowPoint"] = locator
            XCTAssertTrue(try intent().globalInput)
        }
    }

    @MainActor func testWindowDragAdmittedBeforeResolvingScreenPoint() throws {
        let parameters: [String: Any] = ["gestureId": UUID().uuidString, "timeoutMs": 2000, "windowPoint": locator]
        XCTAssertFalse(try NativeDragSession().admit(kind: "drag_begin", parameters: parameters,
                                                    globalInput: true, writable: true))
    }
}
