// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeChromiumRangeReadinessTests: XCTestCase {
    func testBackgroundDOMFocusDoesNotOfferActivationForRangeEdit() {
        let readiness = NativeSelectedTextUnit.chromiumRangeReadiness(foreground: false, receiverReady: true)
        XCTAssertFalse(readiness.ready)
        XCTAssertEqual(readiness.pending, ["foreground"])
        XCTAssertTrue(readiness.preparationOptions.isEmpty)
    }

    func testForegroundSiblingFieldOffersNoPreparationAndReadyOriginalFieldCanDispatch() {
        let pending = NativeSelectedTextUnit.chromiumRangeReadiness(foreground: true, receiverReady: false)
        XCTAssertFalse(pending.ready)
        XCTAssertEqual(pending.pending, ["receiver"])
        XCTAssertTrue(pending.preparationOptions.isEmpty)

        let ready = NativeSelectedTextUnit.chromiumRangeReadiness(foreground: true, receiverReady: true)
        XCTAssertTrue(ready.ready)
        XCTAssertTrue(ready.preparationOptions.isEmpty)
    }

    func testVetoAfterAcknowledgementPreservesCompleteDispatch() async {
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        do {
            _ = try await BuildNativeSelectedTextRoutePass.dispatchChromiumRange(receipt) { accepted in
                try await NativeChromiumRangeReplacement.commit(
                    original: "old", text: "新🙂", onDispatch: { receipt.dispatch = "unknown" },
                    onPosted: accepted, invoke: { _ in (.success, kCFBooleanTrue) },
                    observe: { "old" }, wait: { false })
            }
            XCTFail("The unchanged editor must surface the unconfirmed effect")
        } catch {
            receipt.recordFailure(error)
            XCTAssertEqual(receipt.errorCode, .executionUnknown)
            XCTAssertEqual(receipt.acceptedCount, 1)
            XCTAssertEqual(receipt.dispatch, "dispatched")
            XCTAssertFalse(receipt.succeeded)
        }
    }

    func testRangeEditDeclaresNoActivationOrClipboardUse() {
        let unit = NativeInputUnit.selectedText(.init(
            role: "AXTextArea", replace: true, geckoProvider: nil, pinnedInsertionSelection: nil, webKitRange: nil,
            chromiumRange: .init(presenter: 200, windowID: 100, editorNodeID: 2, webAreaNodeID: 1)))
        let wire = unit.declaration(id: "richRange", supported: true, readiness: NativeReadiness())
        let impact = wire["preparationImpact"] as? [String: String]
        XCTAssertEqual(impact?["activation"], "no")
        XCTAssertEqual(impact?["clipboard"], "no")
    }
}
