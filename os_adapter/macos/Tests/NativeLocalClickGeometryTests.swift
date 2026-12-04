// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

final class NativeLocalClickGeometryTests: XCTestCase {
    @MainActor func testMissingPointerObservationLeavesOtherClickOffersAvailable() {
        for code: FailureCode in [.inputUnavailable, .observationIncomplete, .unsupportedOperation] {
            XCTAssertEqual(SampleNativeClickOffersPass.missingPointerObservation(DriverError("pointer", code: code)), "pointer")
        }
        XCTAssertNotNil(SampleNativeClickOffersPass.missingPointerObservation(NativePreparationUnavailable(description: "mouse")))
        for code: FailureCode in [.staleTarget, .blockedByModal, .permissionRequired, .desktopUnavailable, .executionUnknown] {
            XCTAssertNil(SampleNativeClickOffersPass.missingPointerObservation(DriverError("terminal", code: code)))
        }
        for effect: FailureEffect in [.possible, .partial] {
            XCTAssertNil(SampleNativeClickOffersPass.missingPointerObservation(DriverError("input", code: .inputUnavailable, effect: effect)))
        }
    }

    @MainActor func testCoveringWindowOnlyAuthorizesPreparationForItsOriginalTarget() {
        let element = NativeCoveredWindowClick.offer(17)
        XCTAssertEqual(element.admission, .preparationRequired)
        XCTAssertEqual(element.preparationOptions, ["background"])
        XCTAssertTrue(element.requiresExactElementHit)
        XCTAssertFalse(element.permitsElementPointer(hasActuator: true))
        let pixel = NativeCoveredWindowClick.offer(17, captured: true)
        XCTAssertFalse(pixel.requiresExactElementHit)
        XCTAssertFalse(pixel.permitsElementPointer(hasActuator: false))
        XCTAssertNotEqual(element, NativeCoveredWindowClick.offer(18))
    }

    @MainActor func testClippedImageSearchCanFollowOnlyAnUnsentPressOnTheOriginalButton() throws {
        let target = try NativeTarget(["session": "s", "instance": "a", "rootWindow": "w", "surface": "s",
                                       "node": "button", "capture": NSNull()]).wire
        let intent = try NativeIntent(["kind": "click", "parameters": [:]], mode: "write")
        let command = try NativeUnitCommand(["kind": "native_action", "primitiveId": "press", "target": target,
                                              "foreground": false])
        let offer = NativeClickContract(routeFamily: "macos.axAction.AXPress", delivery: .objectAction,
                                        admission: .ready, reason: nil, preparationOptions: [])
        for inputStarted in [false, true] {
            let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                                            clickContract: "v3", release: {}, cancelActive: {})
            XCTAssertNil(operation.undispatchedButtonPress)
            if inputStarted { operation.recordInputDispatch() }
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            BuildNativeClickFailurePass.run(DriverError("press unavailable", code: .inputUnavailable),
                command: command, operation: operation, offer: offer, receipt: receipt, evidence: NativeClickEvidence(target: target))
            XCTAssertEqual(operation.undispatchedButtonPress, inputStarted ? nil : "button")
        }
    }

    func testCoarseProviderSearchesBoundedInteriorForTheOriginalLeaf() {
        let bounds = CGRect(x: 20, y: 20, width: 160, height: 80)
        let candidates = NativeElementHitSelection.candidates(bounds: bounds, activationPoint: nil)
        let exposedX = bounds.minX + bounds.width * 0.375
        for precise in [false, true] {
            var queries = 0
            let selection: NativeElementHitSelection.Selection<Int>? = NativeElementHitSelection.select(
                candidates, canContinue: { _ in true }, interiorSearchBounds: bounds, query: { point in
                    queries += 1
                    let original = precise && point.point.x == exposedX
                    return .init(evidence: .result(.success, relation: original ? .target : .windowRoot),
                                 hit: original ? 1 : 0, foreground: false)
                })
            XCTAssertEqual(selection?.basis, precise ? .exactHit : .rejected)
            XCTAssertLessThanOrEqual(queries, candidates.count + 12)
        }
    }
}
