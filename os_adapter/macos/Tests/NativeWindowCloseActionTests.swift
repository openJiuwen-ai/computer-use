// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeWindowCloseActionTests: XCTestCase {
    func testOnlyTheOriginalStandardWindowCloseButtonHasNoDocumentPreparation() throws {
        let window = AXUIElementCreateApplication(710)
        let original = AXUIElementCreateApplication(711)
        let sibling = AXUIElementCreateApplication(712)
        let fixed = NativeFixedInputWindow(application: .current, window: window)
        var facts = NativeElementControl.ActionFacts(role: kAXButtonRole,
            actions: [.init(name: kAXPressAction, description: nil)], enabled: true,
            applicationMenuContext: false, foreground: false)
        facts.windowCloseCandidate = original
        XCTAssertNoThrow(try facts.requireWindowClosePress(relationChecked: true))
        XCTAssertThrowsError(try facts.requireWindowClosePress())

        let qualified = try facts.resolvingDocument({ fixed }, subrole: { _ in kAXStandardWindowSubrole },
            closeButton: { candidate in CFEqual(candidate, window) ? original : nil })
        XCTAssertTrue(qualified.windowCloseOwner.map { CFEqual($0, window) } == true)
        XCTAssertNil(qualified.document)
        XCTAssertNoThrow(try qualified.requireWindowClosePress())

        // Both requests use the same physical button and retain the same ready
        // pointer. Only close_window has an independently bound close operation.
        let point = NativeAddressedPointerReceiver.Qualification.exactLocalElementPoint
        func prefersMouse(_ control: NativeElementControl.ActionFacts, _ parameters: [String: Bool]) throws -> Bool {
            let request = try NativeIntent(["kind": "click", "parameters": parameters], mode: "write")
            XCTAssertTrue(request.isPlainAddressedClick)
            return point.prefersReadyDirectedClick(ordinaryButton: control.isOrdinaryButton(for: request))
        }
        let close = ["windowCloseControl": true]
        XCTAssertTrue(try prefersMouse(qualified, [:]))
        XCTAssertFalse(try prefersMouse(qualified, close))
        XCTAssertFalse(try prefersMouse(qualified, ["windowCloseControl": true, "windowCloseControlRecovery": true]))

        for other in [sibling, nil] {
            let unrelated = try facts.resolvingDocument({ fixed }, subrole: { _ in kAXStandardWindowSubrole },
                closeButton: { _ in other })
            XCTAssertNil(unrelated.windowCloseOwner)
            XCTAssertTrue(try prefersMouse(unrelated, close))
            XCTAssertNotNil(unrelated.document)
            XCTAssertThrowsError(try unrelated.requireWindowClosePress()) {
                XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
            }
        }
        let dialog = try facts.resolvingDocument({ fixed }, subrole: { _ in kAXDialogSubrole },
            closeButton: { _ in original })
        XCTAssertNil(dialog.windowCloseOwner)
        XCTAssertTrue(try prefersMouse(dialog, close))
    }

    func testFinalWindowCloseCheckHonorsLiveEnabledEvidence() throws {
        let window = AXUIElementCreateApplication(713)
        for enabled in [true, false, nil] {
            var facts = NativeElementControl.ActionFacts(role: kAXButtonRole,
                actions: [.init(name: kAXPressAction, description: nil)], enabled: enabled,
                applicationMenuContext: false, foreground: false)
            facts.documentEvidence = .windowClose(window)
            if enabled == false {
                XCTAssertThrowsError(try facts.requireWindowClosePress()) {
                    XCTAssertEqual(($0 as? DriverError)?.code, .inputUnavailable)
                }
            } else {
                XCTAssertNoThrow(try facts.requireWindowClosePress())
            }
        }
    }

    func testCloseBindingRejectsTheStillLiveOldButtonWhenItsRelationIsReplaced() {
        let original = AXUIElementCreateApplication(714)
        let replacement = AXUIElementCreateApplication(715)
        for recoverable in [false, true] {
            var reads = 0
            XCTAssertThrowsError(try NativeScopeResolver.checkWindowCloseRelation(original, recoverable: recoverable) {
                reads += 1
                return .value(replacement)
            }) {
                XCTAssertEqual(($0 as? DriverError)?.code, recoverable ? .windowCloseControlReplaced : .staleTarget)
            }
            XCTAssertEqual(reads, 1)
        }
    }

    func testCloseBindingCanRecheckTemporaryUnavailabilityWithoutCallingItReplacement() throws {
        let original = AXUIElementCreateApplication(716)
        for missing in [AXRead<CFTypeRef>.unavailable(.cannotComplete), .unavailable(.noValue), .unsupported] {
            var reads = 0
            XCTAssertNoThrow(try NativeScopeResolver.checkWindowCloseRelation(original, recoverable: true) {
                reads += 1
                return reads == 1 ? missing : .value(original)
            })
            XCTAssertEqual(reads, 2)
            XCTAssertThrowsError(try NativeScopeResolver.checkWindowCloseRelation(original, recoverable: true) { missing }) {
                XCTAssertEqual(($0 as? DriverError)?.code, .observationIncomplete)
            }
        }
    }

    func testCloseBindingIsOnlyAcceptedForANegotiatedClickOnAnOriginalWindowControl() throws {
        let target: [String: Any] = [
            "session": "session", "instance": "instance", "rootWindow": "window", "surface": "scope",
            "node": "closeButton", "capture": NSNull()
        ]
        let marked: [String: Any] = ["kind": "click", "parameters": ["windowCloseControl": true]]
        var begin: [String: Any] = [
            "mode": "write", "target": target, "intent": marked, "clickContract": "v2"
        ]
        let request = try NativeBeginRequest(begin)
        XCTAssertTrue(request.intent.windowCloseControl)
        XCTAssertFalse(request.intent.windowCloseControlRecovery)
        XCTAssertTrue(request.intent.parameters.isEmpty)
        XCTAssertFalse(try NativeIntent(["kind": "click", "parameters": [:]], mode: "write").windowCloseControl)

        begin.removeValue(forKey: "clickContract")
        XCTAssertThrowsError(try NativeBeginRequest(begin))
        begin["clickContract"] = "v2"
        var noControl = target
        noControl["node"] = NSNull()
        begin["target"] = noControl
        XCTAssertThrowsError(try NativeBeginRequest(begin))
        XCTAssertThrowsError(try NativeIntent(
            ["kind": "click", "parameters": ["windowCloseControl": true, "button": "right"]], mode: "write"))

        let recoverable = try NativeIntent(["kind": "click", "parameters": [
            "windowCloseControl": true, "windowCloseControlRecovery": true
        ]], mode: "write")
        XCTAssertTrue(recoverable.windowCloseControl)
        XCTAssertTrue(recoverable.windowCloseControlRecovery)
        XCTAssertTrue(recoverable.parameters.isEmpty)
        XCTAssertThrowsError(try NativeIntent(
            ["kind": "click", "parameters": ["windowCloseControlRecovery": true]], mode: "write"))
    }
}
