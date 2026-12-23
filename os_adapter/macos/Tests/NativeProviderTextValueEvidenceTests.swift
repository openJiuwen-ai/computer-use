// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import CoreGraphics
import XCTest
@testable import ComputerUseDriver

final class NativeProviderTextValueEvidenceTests: XCTestCase {
    private typealias Evidence = NativeProviderTextValueEvidence

    private func scalar(_ bounds: Evidence.Bounds) -> Evidence.Facts {
        Evidence.Facts(
            role: "AXTextField", subrole: .absent, valueWritable: true, enabled: true, editable: .absent,
            valueUTF16Length: 20, rangeLocation: 0, rangeLength: 1, bounds: bounds,
            scope: Evidence.ScopeFacts(
                presenterPID: 123, elementPublicPID: 123, elementActualPID: 123, windowPublicPID: 123,
                webAreaPublicPID: 123, webAreaActualPID: 123, originalWindowID: 7, elementWindowID: 7,
                webAreaWindowID: 7, reachedOriginalWindow: true, exactlyOneWebArea: true,
                elementProviderNodeID: "24", webAreaProviderNodeID: "4"))
    }

    private func textFacts(
        _ contract: NativeElementControl.TextValueContract? = nil, pending: Evidence.Proof? = nil, enabled: Bool? = true
    ) -> NativeElementControl.TextValueFacts {
        NativeElementControl.TextValueFacts(
            contract: contract, enabled: enabled, foreground: false, geckoProvider: nil, pendingProvider: pending)
    }

    func testColdScalarCanWaitWithoutOfferingItsSetterUntilGeometryArrives() {
        var facts = scalar(.rectangle(CGRect(x: 134, y: 189, width: 0, height: 0)))
        let pending = Evidence.waitingProof(facts)
        XCTAssertNotNil(pending)
        XCTAssertNil(Evidence.prove(facts))

        facts.bounds = .rectangle(CGRect(x: 138, y: 243, width: 10, height: 22))
        XCTAssertEqual(Evidence.prove(facts), pending)
        XCTAssertNil(Evidence.waitingProof(facts))

        facts.scope.elementProviderNodeID = "25"
        XCTAssertNotEqual(Evidence.prove(facts), pending)
    }

    private func node(_ description: String, domID: String = "field", classes: [String] = []) -> Int32? {
        Evidence.nativeTextNode(description: description, providerNodeID: "24", domID: domID, classes: classes, names: ["Field", "Area", "spoof input_type=text"])
    }

    private let rendererSelection = "name_from=attribute clips_children (0, 0)-(100, 20) action=activate sel_start=0 sel_end=0 "

    func testOriginalRendererInputAndTextareaSupplyIndependentEvidenceWithoutGlyphs() {
        let input = "id=24 textField EDITABLE FOCUSABLE <input#field> name=Field " + rendererSelection + "input_type=text actions=setValue"
        let area = "id=24 textField EDITABLE FOCUSABLE MULTILINE <textarea.red  large#field> name=Area " + rendererSelection + "font_size=13 actions=setValue"
        XCTAssertEqual(node(input), 24)
        XCTAssertEqual(node(area, classes: ["red", "large"]), 24)
        let coldInput = "id=24 textField EDITABLE FOCUSABLE name=Field " + rendererSelection + "input_type=text actions=setValue"
        let coldArea = "id=24 textField EDITABLE FOCUSABLE MULTILINE class_name=red  large name=Area "
            + rendererSelection + "actions=setValue"
        XCTAssertEqual(node(coldInput), 24)
        XCTAssertEqual(node(coldArea, classes: ["red", "large"]), 24)
        var facts = scalar(.rectangle(.zero))
        facts.nativeTextNode = node(input)
        for size in [0, 5] {
            facts.valueUTF16Length = size
            facts.rangeLength = min(size, 1)
            XCTAssertNotNil(Evidence.prove(facts))
        }
        facts.scope.elementProviderNodeID = "27"
        XCTAssertNil(Evidence.prove(facts))
        facts.scope.elementProviderNodeID = "24"
        facts.enabled = false
        XCTAssertNil(Evidence.prove(facts))
        facts.enabled = true
        facts.valueWritable = false
        XCTAssertNil(Evidence.prove(facts))
    }

    func testColdRendererTreatsTheOriginalValueAsTextInsteadOfControlMetadata() {
        let header = "id=24 textField EDITABLE FOCUSABLE <input#field> name=Field " + rendererSelection
        let value = "record restriction=disabled sel_start=4 input_type=checkbox"
        func parse(_ metadata: String, read: String? = nil) -> Int32? {
            Evidence.nativeTextNode(description: header + metadata + " actions=setValue", providerNodeID: "24",
                                    domID: "field", classes: [], names: ["Field"], value: read ?? value)
        }
        XCTAssertEqual(parse("input_type=text value=" + value), 24)
        XCTAssertEqual(parse("input_type=text value=" + value + " font_size=13 has_aria_attribute=true"), 24)
        XCTAssertNil(parse("restriction=readonly input_type=text value=" + value))
        XCTAssertNil(parse("input_type=checkbox value=" + value))
        XCTAssertNil(parse("input_type=text value=" + value, read: "different"))
        XCTAssertNil(parse("input_type=number value=fake input_type=text value=" + value))
    }

    func testNamesContentsAndCustomTagsCannotForgeRendererControlEvidence() {
        let suffix = " name=Field " + rendererSelection + "input_type=text actions=setValue"
        for prefix in [
            "id=25 textField EDITABLE FOCUSABLE <input#field>",
            "id=24 staticText EDITABLE <input#field>",
            "id=24 textField FOCUSABLE <input#field>",
            "id=24 textField EDITABLE PROTECTED <input#field>",
            "id=24 textField EDITABLE RICHLYEDITABLE <input#field>",
            "id=24 textField EDITABLE <div#field> name=<input#field>",
            "id=24 textField EDITABLE name=Fake <input#field>",
            "id=24 textField EDITABLE <input.fake#field>",
            "id=24 textField EDITABLE <input#mismatch>",
            "id=24 textField EDITABLE <input#field> aria_role=textbox",
        ] {
            XCTAssertNil(node(prefix + suffix), prefix)
        }
        let header = "id=24 textField EDITABLE FOCUSABLE <input#field> " + rendererSelection
        for detail in [
            " input_type=checkbox", " input_type=password", " input_type=number", " input_type=search",
            " name=spoof input_type=text input_type=checkbox", " input_type=checkbox value=spoof input_type=text",
            " name=Field", " input_type=",
        ] {
            XCTAssertNil(node(header + detail + " actions=setValue"), detail)
        }
        XCTAssertNil(node(header + " input_type=text actions=focus"))
        XCTAssertNil(node(header + " input_type=text"))
        XCTAssertNil(node(header + "value=spoof input_type=text actions=setValue"))
        XCTAssertNil(node(header + "restriction=readonly input_type=text actions=setValue"))
        XCTAssertNil(node("id=24 textField EDITABLE <input#field> name=spoof input_type=text "
            + rendererSelection + "font_size=12 actions=setValue"))
        XCTAssertNil(node("id=24 textField EDITABLE <input#field> name=Field name_from=attribute "
            + "font-family=spoof sel_start=0 sel_end=0 input_type=text actions=setValue"))
    }

    func testZeroSizedBoundsCannotAuthorizeReplacementOfAnEmptyEditor() {
        let web = CGPoint(x: 22, y: 84), desktop = CGPoint(x: 0, y: 1440)
        for role in ["AXTextField", "AXTextArea"] {
            for origin in [web, desktop, .zero] {
                var facts = scalar(.rectangle(CGRect(origin: origin, size: .zero)))
                facts.role = role
                facts.valueUTF16Length = 0
                facts.rangeLength = 0
                XCTAssertNil(Evidence.prove(facts))
                XCTAssertNil(Evidence.waitingProof(facts))
            }
        }
    }

    func testColdScalarAtWebOriginCannotAuthorizeReplacementBeforeItsOwnGlyphIsAvailable() {
        let web = CGPoint(x: 22, y: 84), desktop = CGPoint(x: 0, y: 1440)
        var field = scalar(.rectangle(CGRect(origin: web, size: .zero)))
        let pending = Evidence.waitingProof(field)
        XCTAssertNotNil(pending)
        XCTAssertNil(Evidence.prove(field))
        field.bounds = .rectangle(CGRect(origin: desktop, size: .zero))
        XCTAssertEqual(Evidence.waitingProof(field), pending)
        XCTAssertNil(Evidence.prove(field))
        field.bounds = .rectangle(CGRect(x: 26, y: 89, width: 5, height: 10))
        XCTAssertEqual(Evidence.prove(field), pending)
    }

    func testMissingOrUnrelatedEvidenceDoesNotWait() {
        XCTAssertNil(Evidence.waitingProof(scalar(.unavailable(-25205))))
        XCTAssertNil(Evidence.waitingProof(scalar(.rectangle(.null))))
        XCTAssertNil(Evidence.waitingProof(scalar(.rectangle(.infinite))))
        XCTAssertNil(Evidence.waitingProof(scalar(.rectangle(CGRect(x: 0, y: 0, width: 0, height: 22)))))
        var facts = scalar(.rectangle(.zero))
        facts.scope.elementWindowID = 8
        XCTAssertNil(Evidence.waitingProof(facts))
        facts = scalar(.rectangle(.zero))
        facts.role = "AXStaticText"
        XCTAssertNil(Evidence.waitingProof(facts))
    }

    func testAVisibleGlyphDoesNotAuthorizeStaticTextOrAnotherFieldsGeometry() {
        let glyph = Evidence.Bounds.rectangle(CGRect(x: 22, y: 84, width: 7, height: 15))
        var facts = scalar(glyph)
        facts.role = "AXStaticText"
        XCTAssertNil(Evidence.prove(facts))
        facts.role = "AXTextField"
        facts.scope.elementWindowID = 8
        XCTAssertNil(Evidence.prove(facts))
        facts.scope.elementWindowID = 7
        facts.valueWritable = false
        XCTAssertNil(Evidence.prove(facts))
        facts.valueWritable = true
        XCTAssertNotNil(Evidence.prove(facts))
    }

    func testMultilineTextUsesExactNumericRangeEvidenceBeforeOfferingReplacement() {
        var facts = scalar(.rectangle(CGRect(x: 134, y: 189, width: 10, height: 22)))
        let singleLine = Evidence.prove(facts)
        facts.role = "AXTextArea"
        let multiline = Evidence.prove(facts)
        XCTAssertNotNil(multiline)
        XCTAssertNotEqual(multiline, singleLine)

        facts.bounds = .rectangle(CGRect(x: 134, y: 189, width: 0, height: 0))
        XCTAssertNil(Evidence.prove(facts))
        XCTAssertEqual(Evidence.waitingProof(facts), multiline)

        facts.bounds = .rectangle(CGRect(x: 134, y: 189, width: 10, height: 22))
        XCTAssertEqual(Evidence.prove(facts), multiline)
        facts.scope.elementWindowID = 8
        XCTAssertNil(Evidence.prove(facts))
    }

    @MainActor func testGeometryWaitLeavesTimeForOtherRoutesAndDispatch() {
        typealias Query = NativeProviderTextValueQuery
        XCTAssertEqual(Query.geometryWait(now: 20, readyAt: 22, deadline: 24), 2)
        XCTAssertNil(Query.geometryWait(now: 20, readyAt: 22, deadline: 23))
        XCTAssertNil(Query.geometryWait(now: 22, readyAt: 22, deadline: 24))
        XCTAssertNil(Query.geometryWait(now: 20, readyAt: 22, deadline: nil))
    }

    @MainActor func testIncompleteObservationAfterProviderWaitLeavesOtherRoutesAvailable() throws {
        let pending = try XCTUnwrap(Evidence.waitingProof(scalar(.rectangle(.zero))))
        let sampled = try SampleNativeInputRoutesPass.refreshTextValueFacts(matching: pending, check: {}) {
            throw DriverError("optional replacement evidence could not be resampled", code: .observationIncomplete)
        }
        // No stale setter is advertised. Route sampling can continue into the
        // normal keyboard branch, where the receiver is checked independently.
        XCTAssertNil(sampled)
    }

    @MainActor func testExpiredObservationAfterProviderWaitCannotFallBack() throws {
        let pending = try XCTUnwrap(Evidence.waitingProof(scalar(.rectangle(.zero))))
        var expired = false
        XCTAssertThrowsError(try SampleNativeInputRoutesPass.refreshTextValueFacts(
            matching: pending, check: { if expired { throw RequestDeadlineExceeded() } }
        ) {
            expired = true
            throw DriverError("observation expired while resampling", code: .observationIncomplete)
        }) { XCTAssertTrue($0 is RequestDeadlineExceeded) }
    }

    @MainActor func testProviderWaitPropagatesStaleTargetAndCancellation() throws {
        let pending = try XCTUnwrap(Evidence.waitingProof(scalar(.rectangle(.zero))))
        XCTAssertThrowsError(try SampleNativeInputRoutesPass.refreshTextValueFacts(matching: pending, check: {}) {
            throw DriverError("target retired", code: .staleTarget)
        }) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
        XCTAssertThrowsError(try SampleNativeInputRoutesPass.refreshTextValueFacts(matching: pending, check: {}) {
            throw CancellationError()
        }) { XCTAssertTrue($0 is CancellationError) }
    }

    @MainActor func testProviderWaitOnlyAcceptsAnUnchangedAtomicProof() throws {
        let pending = try XCTUnwrap(Evidence.waitingProof(scalar(.rectangle(.zero))))
        var live = scalar(.rectangle(CGRect(x: 0, y: 0, width: 8, height: 12)))
        let contract = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, provider: pending)
        func refreshed(_ contract: NativeElementControl.TextValueContract) throws -> NativeElementControl.TextValueFacts? {
            try SampleNativeInputRoutesPass.refreshTextValueFacts(matching: pending, check: {}) {
                NativeElementControl.TextValueFacts(
                    contract: contract, enabled: true, foreground: false, geckoProvider: nil, pendingProvider: nil)
            }
        }
        XCTAssertEqual(try refreshed(contract)?.contract, contract)
        live.scope.elementProviderNodeID = "25"
        let changed = try XCTUnwrap(Evidence.prove(live))
        let changedContract = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, provider: changed)
        XCTAssertNil(try refreshed(changedContract)?.contract)
    }

    @MainActor func testConflictingAtomicReplacementQualifiesOnlyACleanNoInputReceiptForFallback() throws {
        var facts = scalar(.rectangle(CGRect(x: 0, y: 0, width: 8, height: 12)))
        let proof = try XCTUnwrap(Evidence.prove(facts))
        let selected = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, provider: proof)
        facts.bounds = .rectangle(.zero)
        facts.scope.elementProviderNodeID = "25"
        let different = try XCTUnwrap(Evidence.waitingProof(facts))
        let intent = try NativeIntent(["kind": "replace", "parameters": ["text": "new text"]], mode: "write")
        let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: [:],
            release: {}, cancelActive: {})
        defer { _ = operation.finish() }
        XCTAssertThrowsError(try NativeElementControl.requireCurrentTextValueContract(selected) {
            textFacts(pending: different)
        }) { error in
            XCTAssertTrue(error is NativeRouteUnavailable)
            let clean = NativeExecutionReceipt(target: [:], onEffect: {})
            BuildNativeFailureReceiptPass.run(error, kind: selected.unit, foreground: false, id: "text",
                op: operation, receipt: clean)
            XCTAssertEqual(clean.errorCode, .inputUnavailable)
            XCTAssertEqual(clean.retryReason, "routeUnavailable")
            XCTAssertEqual(clean.dispatch, "notDispatched")
            XCTAssertFalse(operation.inputStarted)

            operation.recordUnconfirmedCleanup()
            let unconfirmed = NativeExecutionReceipt(target: [:], onEffect: {})
            BuildNativeFailureReceiptPass.run(error, kind: selected.unit, foreground: false, id: "text",
                op: operation, receipt: unconfirmed)
            XCTAssertNil(unconfirmed.retryReason)
        }
    }

    @MainActor func testMissingAtomicEvidenceRequestsReinspectionWithoutReplacingOrDispatchingItsContract() throws {
        let proof = try XCTUnwrap(Evidence.prove(scalar(.rectangle(CGRect(x: 0, y: 0, width: 8, height: 12)))))
        let selected = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, provider: proof)
        let property = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, independent: false)
        let intent = try NativeIntent(["kind": "replace", "parameters": ["text": "new text"]], mode: "write")
        let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: [:],
            release: {}, cancelActive: {})
        defer { _ = operation.finish() }
        try operation.bindInputTarget([:]) { {} }
        for facts in [textFacts(), textFacts(property), textFacts(pending: proof)] {
            XCTAssertThrowsError(try NativeElementControl.requireCurrentTextValueContract(selected) { facts }) { error in
                let clean = NativeExecutionReceipt(target: [:], onEffect: {})
                BuildNativeFailureReceiptPass.run(error, kind: selected.unit, foreground: false, id: "text",
                    op: operation, receipt: clean)
                XCTAssertEqual(clean.errorCode, .inputUnavailable)
                XCTAssertEqual(clean.retryReason, "preconditionChanged")
                XCTAssertEqual(clean.dispatch, "notDispatched")
                XCTAssertFalse(operation.inputStarted)

                let unconfirmed = NativeExecutionReceipt(target: [:], onEffect: {})
                unconfirmed.recordCleanupUnknown()
                BuildNativeFailureReceiptPass.run(error, kind: selected.unit, foreground: false, id: "text",
                    op: operation, receipt: unconfirmed)
                XCTAssertNil(unconfirmed.retryReason)
            }
        }
        XCTAssertNoThrow(try NativeElementControl.requireCurrentTextValueContract(selected) { textFacts(selected) })
    }

    @MainActor func testAtomicRecoveryReoffersOnlySameProviderAndLeavesIndependentAlternatives() throws {
        var facts = scalar(.rectangle(CGRect(x: 0, y: 0, width: 8, height: 12)))
        let original = try XCTUnwrap(Evidence.prove(facts))
        facts.scope.elementProviderNodeID = "25"
        let different = try XCTUnwrap(Evidence.prove(facts))
        let expected = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, provider: original)
        let changed = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, provider: different)
        let property = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, independent: false)
        let independent = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, independent: true)
        let target = ["node": "fixed field"]
        let intent = try NativeIntent(["kind": "replace", "parameters": ["text": "new text"]], mode: "write")
        let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
            release: {}, cancelActive: {})
        defer { _ = operation.finish() }
        try operation.bindInputTarget(target) { {} }

        func offered(_ facts: NativeElementControl.TextValueFacts) -> NativeElementControl.TextValueContract? {
            SampleNativeInputRoutesPass.selectableTextValueContract(facts, target: target, operation: operation)
        }
        XCTAssertEqual(offered(textFacts(changed)), changed)
        XCTAssertThrowsError(try NativeElementControl.requireCurrentTextValueContract(expected) { textFacts() }) { error in
            let unrelated = NativeExecutionReceipt(target: ["node": "other field"], onEffect: {})
            BuildNativeFailureReceiptPass.run(error, kind: expected.unit, foreground: false, id: "text",
                op: operation, receipt: unrelated)
            XCTAssertNil(unrelated.retryReason)
            XCTAssertEqual(offered(textFacts(changed)), changed)

            let clean = NativeExecutionReceipt(target: target, onEffect: {})
            BuildNativeFailureReceiptPass.run(error, kind: expected.unit, foreground: false, id: "text",
                op: operation, receipt: clean)
            XCTAssertEqual(clean.retryReason, "preconditionChanged")
        }
        XCTAssertEqual(offered(textFacts(expected)), expected)
        // No setter shortcut here. The normal keyboard branch can run its own checks.
        XCTAssertNil(offered(textFacts(changed)))
        XCTAssertNil(offered(textFacts(property, pending: different)))
        XCTAssertEqual(offered(textFacts(property)), property)
        XCTAssertEqual(offered(textFacts(independent)), independent)
        XCTAssertFalse(operation.inputStarted)
    }

    @MainActor func testExpiredAtomicReplacementRecheckCannotAuthorizeFallback() throws {
        let proof = try XCTUnwrap(Evidence.prove(scalar(.rectangle(CGRect(x: 0, y: 0, width: 8, height: 12)))))
        let selected = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, provider: proof)
        try RequestDiagnostics.$deadline.withValue(0) {
            XCTAssertThrowsError(try NativeElementControl.requireCurrentTextValueContract(selected) { textFacts() }) {
                XCTAssertTrue($0 is RequestDeadlineExceeded)
            }
        }
    }

    @MainActor func testAcceptedEditorFocusAndCompetingReceiverDoNotPermitBlindValueReplay() throws {
        let proof = try XCTUnwrap(Evidence.prove(scalar(.rectangle(CGRect(x: 0, y: 0, width: 8, height: 12)))))
        let value = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, provider: proof)
        let independent = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, independent: true)
        let original = AXUIElementCreateApplication(901), neighbor = AXUIElementCreateApplication(902)
        var prepared: (node: String, editor: AXUIElement)?
        func attempt(_ outcome: AXError) throws {
            try NativeReceiverPreparation.setFocus(original, detail: "native element focus", check: {}, onPreparation: { _ in },
                onAccepted: { prepared = ("requested", $0) }, set: { _, _, _ in outcome })
        }
        let check = BuildNativeTextValueRoutePass.checkPreparedEditor(_:node:prepared:current:)
        try attempt(.attributeUnsupported)
        XCTAssertNil(prepared)
        XCTAssertNoThrow(try check(value, "requested", prepared) { _ in XCTFail(); return neighbor })
        try attempt(.success)
        XCTAssertNotNil(prepared)
        XCTAssertNoThrow(try check(independent, "requested", prepared) { _ in XCTFail(); return neighbor })
        XCTAssertNoThrow(try check(value, "other", prepared) { _ in XCTFail(); return neighbor })
        XCTAssertNoThrow(try check(value, "requested", prepared) { _ in nil })
        XCTAssertNoThrow(try check(value, "requested", prepared) { _ in original })
        var invoked = false
        XCTAssertThrowsError(try NativeElementControl.dispatchTextValue(
            element: original, onDispatch: { try $0() }, validate: {
                try check(value, "requested", prepared) { pid in
                    XCTAssertEqual(pid, 123)
                    return neighbor
                }
            }, invoke: { invoked = true; return .success })) { XCTAssertTrue($0 is NativeRouteUnavailable) }
        XCTAssertFalse(invoked)
    }

    @MainActor func testProviderValueRefreshUsesOnlyTheRetainedOriginalWindow() throws {
        let proof = try XCTUnwrap(Evidence.prove(scalar(.rectangle(CGRect(x: 0, y: 0, width: 8, height: 12)))))
        let value = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, provider: proof)
        let other = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, independent: true)
        func input(_ pid: Int32, _ window: UInt32) -> NativeChromiumWindowRead.Input {
            .init(process: .init(pid: pid, parent: 1, seconds: 1, microseconds: 0, executable: "editor"), window: window)
        }
        let resolve = BuildNativeTextValueRoutePass.providerWindow(_:foreground:retained:)
        let original = resolve(value, false) { input(123, 7) }
        XCTAssertEqual(original?.window, 7)
        XCTAssertEqual(original?.process.pid, 123)
        XCTAssertNil(resolve(value, false) { input(123, 8) })
        XCTAssertNil(resolve(value, false) { input(124, 7) })
        XCTAssertNil(resolve(value, false) { nil })
        XCTAssertNil(resolve(value, true) { XCTFail(); return nil })
        XCTAssertNil(resolve(other, false) { XCTFail(); return nil })
    }

    @MainActor func testAtomicReplacementQualificationPreservesAnExactContractAndStaleTargetError() throws {
        let proof = try XCTUnwrap(Evidence.prove(scalar(.rectangle(CGRect(x: 0, y: 0, width: 8, height: 12)))))
        let selected = NativeElementControl.TextValueContract(role: "AXTextField", subrole: nil, provider: proof)
        XCTAssertTrue(selected.independent, "AXValue addresses the original field without a keyboard receiver")
        XCTAssertEqual(selected.unit, "native_value_replace", "an AXValue setter cannot promise a cancelable beforeinput")
        XCTAssertNoThrow(try NativeElementControl.requireCurrentTextValueContract(selected) { textFacts(selected) })
        XCTAssertThrowsError(try NativeElementControl.requireCurrentTextValueContract(selected) {
            throw DriverError("retained text field disappeared", code: .staleTarget)
        }) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
    }

    @MainActor func testPossibleSetterEffectDoesNotAuthorizeAnotherRoute() async throws {
        let intent = try NativeIntent(["kind": "replace", "parameters": ["text": "new text"]], mode: "write")
        let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: [:],
            release: {}, cancelActive: {})
        defer { _ = operation.finish() }
        let first = try await operation.execute(step: 1, payload: Data("first".utf8)) {
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            receipt.dispatch = "unknown"
            operation.recordInputDispatch()
            let failure = DriverError("native setter returned AX error", code: .executionUnknown, effect: .possible)
            BuildNativeFailureReceiptPass.run(failure, kind: "native_text_edit", foreground: false, id: "text",
                op: operation, receipt: receipt)
            return receipt.wire
        }
        XCTAssertEqual(first["dispatch"] as? String, "unknown")
        XCTAssertTrue(first["retryReason"] is NSNull)
        do {
            _ = try await operation.execute(step: 2, payload: Data("second".utf8)) {
                XCTFail("a second native unit must not run after possible input")
                return [:]
            }
            XCTFail("the operation should have rejected further input")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .executionUnknown)
            XCTAssertEqual(error.effect, .possible)
        }
    }
}
