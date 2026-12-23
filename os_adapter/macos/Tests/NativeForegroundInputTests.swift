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

    @MainActor func testObservationCannotActivateAnotherWindowOrBorrowAnInputLease() async throws {
        let window: [String: Any] = [
            "session": "s", "instance": "i", "rootWindow": "w", "surface": "w",
            "node": NSNull(), "capture": NSNull()
        ]
        for writable in [false, true] {
            let intent = try NativeIntent(["kind": writable ? "focus" : "read", "parameters": [:]],
                                          mode: writable ? "write" : "read")
            let op = NativeOperation(timeoutMs: 1000, writable: writable, intent: intent, target: window,
                                     release: {}, cancelActive: {})
            defer { _ = op.finish() }
            var requested = window
            if !writable { requested["surface"] = "another" }
            do {
                _ = try await NativeObservationPreparation.run(
                    ["operation": op.token, "target": requested] as [String: Any], operation: { _ in op },
                    resolve: { _ in
                        XCTFail("Rejected preparation must not reach the desktop")
                        throw DriverError("unexpected resolution", code: .executionFailed)
                    }, onEffect: { XCTFail("Unexpected window activation") })
                XCTFail("An incompatible operation prepared the window")
            } catch let error as DriverError {
                XCTAssertEqual(error.code, .invalidRequest)
            }
        }
    }

    @MainActor func testWindowDragAdmittedBeforeResolvingScreenPoint() throws {
        let parameters: [String: Any] = ["gestureId": UUID().uuidString, "timeoutMs": 2000, "windowPoint": locator]
        XCTAssertFalse(try NativeDragSession().admit(kind: "drag_begin", parameters: parameters,
                                                    globalInput: true, writable: true))
    }
}
