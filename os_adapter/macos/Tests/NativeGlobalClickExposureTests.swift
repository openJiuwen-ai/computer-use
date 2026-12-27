// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

final class NativeGlobalClickExposureTests: XCTestCase {
    func testMenuButtonClickPrefersDisclosureOverEditableCenter() throws {
        let frame = CGRect(x: 500, y: 200, width: 96, height: 32)
        let at = try XCTUnwrap(NativeGlobalClickTarget.menuButtonPoint(
            in: frame, role: "AXMenuButton", actions: ["AXShowMenu", "AXPress"]))
        XCTAssertEqual(at.x, 583, accuracy: 0.5)
        XCTAssertEqual(at.y, frame.midY)
        let narrow = CGRect(x: -300, y: 0, width: 18, height: 32)
        XCTAssertEqual(NativeGlobalClickTarget.menuButtonPoint(
            in: narrow, role: "AXMenuButton", actions: ["AXShowMenu"]), CGPoint(x: -291, y: 16))
    }

    func testMenuPointRequiresBothMenuButtonRoleAndShowMenu() {
        let frame = CGRect(x: 500, y: 200, width: 96, height: 32)
        for role in ["AXButton", "AXPopUpButton", "AXTextField", "AXComboBox"] {
            XCTAssertNil(NativeGlobalClickTarget.menuButtonPoint(in: frame, role: role, actions: ["AXShowMenu"]))
        }
        XCTAssertNil(NativeGlobalClickTarget.menuButtonPoint(in: frame, role: nil, actions: nil))
        XCTAssertNil(NativeGlobalClickTarget.menuButtonPoint(in: frame, role: "AXMenuButton", actions: ["AXPress"]))
        XCTAssertNil(NativeGlobalClickTarget.menuButtonPoint(in: frame, role: "AXMenuButton", actions: nil))
        XCTAssertNil(NativeGlobalClickTarget.menuButtonPoint(in: .zero, role: "AXMenuButton", actions: ["AXShowMenu"]))
    }

    func testShowWindowNeedsAnExplicitGlobalRequest() throws {
        let input: [String: Any] = ["kind": "showWindow", "globalInput": true, "parameters": ["window": [:]]]
        XCTAssertEqual(try NativeIntent(input, mode: "write").kind, "showWindow")
        XCTAssertThrowsError(try NativeIntent(input, mode: "read"))
        XCTAssertThrowsError(try NativeIntent(["kind": "showWindow", "parameters": [:]], mode: "write"))
    }

    func testExposureReportsOnlyTheIdentityReturnedAtThisPoint() {
        XCTAssertEqual(NativeGlobalClickTarget.Exposure(window: 2, hit: 2), .target)
        XCTAssertEqual(NativeGlobalClickTarget.Exposure(window: 2, hit: 7), .otherWindow(7))
        XCTAssertEqual(NativeGlobalClickTarget.Exposure(window: 2, hit: nil), .unresolved)
        XCTAssertNotEqual(NativeGlobalClickTarget.Exposure.target.failure, NativeGlobalClickTarget.Exposure.unresolved.failure)
        XCTAssertTrue(NativeGlobalClickTarget.Exposure.otherWindow(7).failure.contains("7"))
    }

    @MainActor
    func testAcceptedActivationThatLeavesOriginalAppInFrontGetsOneBoundedPreparation() async throws {
        // A regular unbundled AppKit window can accept activation and remain behind the user.
        let recovery = ForegroundActivation.Recovery(center: NotificationCenter()) { true }
        defer { recovery.stop() }
        var events = [String]()
        var tick = 3.11
        func poll() -> Bool {
            recovery.prepare(started: 3, deadline: 3.18, now: { tick }, writable: { until in
                events.append("read")
                XCTAssertEqual(until, 3.18, accuracy: 0.001)
                tick += 0.02
                return true
            }, validate: {
                events.append("resolve original point")
            }, request: { timeout in
                events.append("prepare")
                XCTAssertEqual(timeout, 0.03, accuracy: 0.001)
            })
        }
        XCTAssertFalse(poll())
        XCTAssertTrue(events.isEmpty)
        tick = 3.13
        XCTAssertTrue(poll())
        XCTAssertFalse(poll())
        XCTAssertEqual(events, ["read", "resolve original point", "prepare"])
    }

    @MainActor
    func testActivationRecoveryDoesNotReclaimChangedForegroundOrOutliveDeadline() async throws {
        for interrupt in ["unsupported", "timeout", "user", "returned", "already", "cancel", "stale"] {
            let center = NotificationCenter()
            var unchanged = true
            let recovery = ForegroundActivation.Recovery(center: center) { unchanged }
            defer { recovery.stop() }
            var tick = 5.2, reads = 0
            if interrupt == "already" {
                center.post(name: NSWorkspace.didActivateApplicationNotification, object: nil)
            }
            func poll() throws -> Bool {
                try recovery.prepare(started: 5, deadline: 5.9, now: { tick }, writable: { until in
                    reads += 1
                    XCTAssertEqual(until, 5.3, accuracy: 0.001)
                    if interrupt == "user" { unchanged = false }
                    if interrupt == "returned" {
                        center.post(name: NSWorkspace.didActivateApplicationNotification, object: nil)
                    }
                    return interrupt != "unsupported"
                }, validate: {
                    if interrupt == "timeout" { tick = 6 }
                    if interrupt == "cancel" { throw CancellationError() }
                    if interrupt == "stale" { throw DriverError("window closed", code: .staleTarget) }
                }, request: { _ in XCTFail("unexpected second request after \(interrupt)") })
            }
            if ["cancel", "stale"].contains(interrupt) {
                XCTAssertThrowsError(try poll())
            } else {
                XCTAssertFalse(try poll())
            }
            unchanged = true
            XCTAssertFalse(try poll())
            XCTAssertEqual(reads, interrupt == "already" ? 0 : 1)
        }
    }
}
