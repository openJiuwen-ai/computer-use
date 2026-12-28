// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

final class NativeGlobalClickExposureTests: XCTestCase {
    @MainActor
    func testActivationQueriesOnceBeforeChoosingAPointerOrAPress() async throws {
        let click = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: ["button": "left"],
                                            foreground: false, element: true)
        for names in [nil, [], ["AXShowMenu"], ["AXPress", "AXPress"]] as [[String]?] {
            var reads = 0, presses = 0
            let pressed = try await NativeGlobalClickTarget.pressIfOffered(click, actions: {
                reads += 1
                return names
            }) { presses += 1 }
            XCTAssertEqual(reads, 1)
            XCTAssertEqual(pressed, names?.contains("AXPress") == true)
            XCTAssertEqual(presses, pressed ? 1 : 0)
        }
    }

    @MainActor
    func testUncertainActivationDoesNotReturnToPointerRoute() async throws {
        struct Uncertain: Error {}
        let click = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: [String: Any](),
                                            foreground: false, element: true)
        var reads = 0, presses = 0
        do {
            _ = try await NativeGlobalClickTarget.pressIfOffered(click, actions: {
                reads += 1
                return ["AXPress"]
            }) {
                presses += 1
                throw Uncertain()
            }
            XCTFail("a failed press must propagate the error")
        } catch is Uncertain {}
        XCTAssertEqual(reads, 1)
        XCTAssertEqual(presses, 1)
    }

    @MainActor
    func testActivationExcludesExplicitPointerGestures() async throws {
        let options: [[String: Any]] = [["button": "right"], ["count": 2], ["x": 20, "y": 10]]
        for option in options {
            let click = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: option,
                                                foreground: false, element: option["x"] == nil)
            do {
                _ = try await NativeGlobalClickTarget.pressIfOffered(click, actions: {
                    XCTFail("an explicit pointer gesture cannot query actions")
                    return nil
                }) { XCTFail("an explicit pointer gesture cannot activate") }
                XCTFail("expected invalid activation")
            } catch is DriverError {}
        }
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
