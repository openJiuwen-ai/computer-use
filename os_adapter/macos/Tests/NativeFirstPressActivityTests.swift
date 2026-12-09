// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeFirstPressActivityTests: XCTestCase {
    private let point = CGPoint(x: 24, y: 36)
    private let windowID: CGWindowID = 827

    private func click(global: Bool = false, count: Int = 1) throws
        -> NativePointerEvents {
        var parameters: [String: Any] = global ? ["x": point.x, "y": point.y] : [:]
        parameters["count"] = count
        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: parameters,
            foreground: false, element: !global, screen: global)
        return try NativePointerEvents(request: request, from: point, to: nil,
            viewport: CGSize(width: 100, height: 80), source: XCTUnwrap(CGEventSource(stateID: .privateState)),
            windowID: global ? nil : windowID, positionBeforeGesture: false, doubleClickInterval: 1)
    }

    func testFirstPressPreparesAfterReceiverCheckWhenForegroundWasLost() async throws {
        var active = true
        var preparations = 0
        var downs = 0
        var ups = 0
        try await click(count: 2).deliver(
            check: { _, _ in if preparations == 0 { active = false } },
            post: { event, _ in
                if event.type == .leftMouseDown {
                    XCTAssertEqual(NativeInputActivity.stage, .input)
                    XCTAssertTrue(active, "The first press can be consumed by activation")
                    downs += 1
                }
                if event.type == .leftMouseUp { ups += 1 }
            }, canRelease: { true }, skipped: { XCTFail("missing release") }, onDispatch: {}, onPosted: {},
            preparePointerContext: {
                XCTAssertEqual(NativeInputActivity.stage, .preparation)
                preparations += 1
                XCTAssertFalse(active)
                active = true
            })
        XCTAssertEqual(preparations, 1)
        XCTAssertEqual(downs, 2)
        XCTAssertEqual(ups, 2)
    }

    func testReceiverRemovedDuringFirstPressPreparationGetsNoBusinessInput() async throws {
        var originalExists = true
        var checks = [Bool]()
        do {
            try await click().deliver(
                check: { _, _ in
                    checks.append(originalExists)
                    if !originalExists { throw DriverError("removed original", code: .staleTarget) }
                }, post: { _, _ in XCTFail("input reached a replacement") },
                canRelease: { true }, skipped: { XCTFail("no held button") },
                onDispatch: { XCTFail("no original receiver") }, onPosted: {},
                preparePointerContext: { originalExists = false })
            XCTFail("expected original receiver loss")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .staleTarget)
        }
        XCTAssertEqual(checks, [true, false])
    }

    func testOnlyAddressedPressChecksItsReceiverAcrossOptionalActivity() async throws {
        for global in [false, true] {
            var preparations = 0, checks = 0
            var events = [CGEventType]()
            try await click(global: global).deliver(
                check: { _, _ in checks += 1 }, post: { event, _ in events.append(event.type) },
                canRelease: { true }, skipped: { XCTFail("missing release") }, onDispatch: {}, onPosted: {},
                preparePointerContext: { preparations += 1 })
            XCTAssertEqual(preparations, global ? 0 : 1)
            XCTAssertEqual(checks, 2)
            XCTAssertEqual(events, global ? [.mouseMoved, .leftMouseDown, .leftMouseUp] : [.leftMouseDown, .leftMouseUp])
        }
    }
}
