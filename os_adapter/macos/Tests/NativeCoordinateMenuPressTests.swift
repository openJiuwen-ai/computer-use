// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeCoordinateMenuPressTests: XCTestCase {
    func testIncompleteMenuEvidencePreservesAnIndependentMouseOffer() {
        XCTAssertEqual(NativeMenuCommandPolicy.clickEvidence(provider: nil, accelerator: true, submenu: false), .unknown)
        XCTAssertEqual(NativeMenuCommandPolicy.clickEvidence(provider: true, accelerator: nil, submenu: false), .unknown)
        XCTAssertEqual(NativeMenuCommandPolicy.clickEvidence(provider: true, accelerator: true, submenu: nil), .unknown)
        XCTAssertEqual(NativeMenuCommandPolicy.clickEvidence(provider: true, accelerator: nil, submenu: true), .ordinary)
        XCTAssertEqual(NativeMenuCommandPolicy.offer(presented: true, available: true).admission, .ready)
        let pending = NativeMenuCommandPolicy.offer(presented: false, available: true)
        XCTAssertEqual(pending.admission, .preparationRequired)
        XCTAssertEqual(pending.preparationOptions, ["background"])
        XCTAssertEqual(NativeMenuCommandPolicy.offer(presented: true, available: false).admission, .unavailable)
    }

    func testExactCapturedMenuLeafUsesActionOnlyWhenClickSemanticsMatch() throws {
        let frame = CGRect(x: 24, y: 36, width: 120, height: 90)
        let point = CGPoint(x: 48, y: 64)
        let window = WindowGeometry.WindowMapping(id: 827, pid: 24, frame: frame, title: nil, width: 120, height: 90)
        let menu = AXUIElementCreateApplication(241), item = AXUIElementCreateApplication(242)
        var query = NativeCoordinateMenuPress.Queries()
        query.hit = { _, _ in item }
        query.role = { CFEqual($0, item) ? kAXMenuItemRole : kAXMenuRole }
        query.parent = { CFEqual($0, item) ? menu : nil }
        query.frame = { _ in frame }
        query.enabled = { _ in true }
        query.children = { _ in [] }
        query.press = { _ in true }
        query.pid = { _ in window.pid }
        query.visible = { CFEqual($0, menu) ? [item] : nil }
        query.presented = { CFEqual($0, menu) && $1.id == window.id }

        for (electron, accelerator, expectsAction) in [(true, "T", false), (true, "", true), (false, "T", true)] {
            let action = try NativeCoordinateMenuPress.actionCandidate(
                at: point, window: window, requiresTrackingPointer: { object in
                    XCTAssertTrue(CFEqual(object, item))
                    return NativeMenuCommandPolicy.clickEvidence(provider: electron, accelerator: !accelerator.isEmpty, submenu: false) != .ordinary
                }, queries: query)
            XCTAssertEqual(action != nil, expectsAction)
            if let action {
                XCTAssertTrue(CFEqual(action.element, item))
                XCTAssertTrue(CFEqual(action.menu, menu))
            }
        }
        let located = try XCTUnwrap(NativeCoordinateMenuPress.candidate(at: point, window: window, queries: query))
        XCTAssertTrue(CFEqual(located.element, item))
        XCTAssertTrue(CFEqual(located.menu, menu))

        let trackingLeaf: (AXUIElement) -> Bool = { CFEqual($0, item) }
        try NativeCoordinateMenuPress.requirePointerTracking(
            at: point, window: window, requiresTrackingPointer: trackingLeaf,
            physicalPopup: { _ in true }, physicalPointer: { point }, queries: query)
        XCTAssertThrowsError(try NativeCoordinateMenuPress.requirePointerTracking(
            at: point, window: window, requiresTrackingPointer: trackingLeaf,
            physicalPopup: { _ in false }, physicalPointer: {
                XCTFail("tracking must stop before checking the pointer")
                return point
            }, queries: query))
        XCTAssertThrowsError(try NativeCoordinateMenuPress.requirePointerTracking(
            at: point, window: window, requiresTrackingPointer: trackingLeaf,
            physicalPopup: { _ in true }, physicalPointer: { .zero }, queries: query))
        try NativeCoordinateMenuPress.requirePointerTracking(
            at: point, window: window, requiresTrackingPointer: { _ in false },
            physicalPopup: { _ in XCTFail("the ordinary menu leaf does not use tracking checks"); return false },
            physicalPointer: { nil }, queries: query)

        let caption = AXUIElementCreateApplication(243)
        query.hit = { _, _ in caption }
        query.role = { CFEqual($0, caption) ? kAXStaticTextRole : CFEqual($0, item) ? kAXMenuItemRole : kAXMenuRole }
        query.parent = { CFEqual($0, caption) ? item : CFEqual($0, item) ? menu : nil }
        query.children = { CFEqual($0, item) ? [caption] : [] }
        for captionOwnsPress: Bool? in [false, true, nil] {
            query.press = { CFEqual($0, item) ? true : captionOwnsPress }
            let action = try NativeCoordinateMenuPress.actionCandidate(
                at: point, window: window, requiresTrackingPointer: { _ in false }, queries: query)
            XCTAssertEqual(action != nil, captionOwnsPress == false)
            XCTAssertThrowsError(try NativeCoordinateMenuPress.requirePointerTracking(
                at: point, window: window, requiresTrackingPointer: { _ in true },
                physicalPopup: { _ in false }, physicalPointer: { nil }, queries: query))
        }
    }

    func testPossibleMenuActionEffectCannotAuthorizePointerFallback() throws {
        let target = try NativeTarget(["session": "session", "instance": "app", "rootWindow": "window",
            "surface": "surface", "node": NSNull(), "capture": "image"]).wire
        let command = try NativeUnitCommand(["kind": "native_action", "primitiveId": "press",
            "target": target, "foreground": false])
        let intent = try NativeIntent(["kind": "click", "parameters": ["x": 24, "y": 36]], mode: "write")
        for attempted in [false, true] {
            let attempt = NativeCoordinateMenuPress.Attempt()
            let press = NativeCoordinateMenuPress(element: AXUIElementCreateApplication(241),
                menu: AXUIElementCreateApplication(242), application: .current, capture: "image",
                pixels: CGPoint(x: 24, y: 36), windowID: 827, attempt: attempt)
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                clickContract: "v2", release: {}, cancelActive: {})
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let evidence = NativeClickEvidence(target: target)
            if attempted {
                receipt.dispatch = "unknown"
                operation.recordInputDispatch()
                evidence.markCall("nativeAction")
                evidence.markReturned()
            }
            let error = attempted ? DriverError("Press effect is possible", code: .executionUnknown, effect: .possible)
                : DriverError("Press qualification changed", code: .inputUnavailable)
            BuildNativeClickFailurePass.run(error, command: command, operation: operation,
                offer: press.offer, receipt: receipt, evidence: evidence)
            XCTAssertEqual(attempt.rejectedBeforeDispatch, !attempted)
            XCTAssertEqual(receipt.dispatch, attempted ? "unknown" : "notDispatched")
            XCTAssertEqual(receipt.retryReason, attempted ? nil : "preconditionChanged")
            XCTAssertEqual(operation.inputStarted, attempted)
        }
    }
}
