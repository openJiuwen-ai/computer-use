// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeLocalClickGeometryTests: XCTestCase {
    @MainActor func testAChildRegionNeedsExclusiveGeometryAndDirectedClick() throws {
        let bounds = CGRect(x: 40, y: 50, width: 12, height: 18)
        let point = CGPoint(x: 46, y: 58)
        let neighbor = bounds.offsetBy(dx: bounds.width, dy: 0)
        XCTAssertTrue(NativeElementHitSelection.uniqueChildRegion(at: point, selected: bounds, siblings: [neighbor]))
        XCTAssertFalse(NativeElementHitSelection.uniqueChildRegion(
            at: point, selected: bounds, siblings: [neighbor.offsetBy(dx: -6, dy: 0)]))

        let child = NativeAddressedPointerReceiver(role: kAXStaticTextRole, actions: [kAXPressAction])
        let receiver = try XCTUnwrap(child.retainedElementQualification(
            basis: .localChildRegion, preparation: .geometryReady, exactOriginalHit: false, popup: false,
            mouseButton: "left"))
        XCTAssertEqual(receiver.requirement(captured: false), .addressedWindow)
        XCTAssertNil(receiver.requirement(captured: true))
        XCTAssertTrue(NativeElementPointerUnit.allowsDispatchBasis(
            .localChildRegion, requirement: .addressedWindow, exactOriginalHit: false, hasMember: false))
        XCTAssertFalse(NativeElementPointerUnit.allowsDispatchBasis(
            .localChildRegion, requirement: .addressedWindow, exactOriginalHit: false, hasMember: true))
        XCTAssertFalse(NativeElementPointerUnit.allowsDispatchBasis(
            .localChildRegion, requirement: .addressedWindow, exactOriginalHit: false, hasMember: false, kind: .drag))
        XCTAssertFalse(NativeElementPointerUnit.allowsDispatchBasis(
            .localChildRegion, requirement: .contentReceiver, exactOriginalHit: false, hasMember: false))
    }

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

    @MainActor func testWindowOrderingUsesAnAvailableOriginalWindowMechanism() {
        XCTAssertEqual(NativeCoveredWindowClick.ordering(mainWritable: true, canRaise: false), .selectMain)
        XCTAssertEqual(NativeCoveredWindowClick.ordering(mainWritable: false, canRaise: true), .raise)
        XCTAssertNil(NativeCoveredWindowClick.ordering(mainWritable: false, canRaise: false))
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

    func testCompetingCaptionLeavesAnExposedPointOnTheOriginalControl() throws {
        let bounds = CGRect(x: 8, y: 439, width: 58.5, height: 19)
        let caption = bounds.insetBy(dx: 4, dy: 2)
        let candidates = NativeElementHitSelection.candidates(bounds: bounds, activationPoint: nil)
        for exactHit in [true, false] {
            let result: NativeElementHitSelection.Selection<String>? = NativeElementHitSelection.select(
                candidates, canContinue: { _ in true }, interiorSearchBounds: bounds,
                competingFrame: { $0 == "caption" ? caption : nil },
                query: { candidate in
                    let exposed = candidate.point.x < caption.minX || candidate.point.x > caption.maxX
                        || candidate.point.y < caption.minY || candidate.point.y > caption.maxY
                    let original = exposed && exactHit
                    return .init(evidence: .result(.success, relation: original ? .target : .otherControl),
                                 hit: original ? "target" : "caption", foreground: false)
                })
            let selection = try XCTUnwrap(result)
            XCTAssertEqual(selection.basis, exactHit ? .exactHit : .rejected)
            if exactHit { XCTAssertTrue(selection.candidate.isInterior) }
        }
    }

    func testRecreatedChildReferencesRequireOneLiveSlotInTheirCommonParent() {
        typealias Control = NativeRecreatedChildHit.Control
        let rowFrame = CGRect(x: 10, y: 20, width: 160, height: 20)
        let original = Control(role: "AXGroup", title: "Layer", frame: rowFrame)
        let neighbor = Control(role: "AXGroup", title: "Layer", frame: rowFrame.offsetBy(dx: 0, dy: 20))
        let overlay = Control(role: "AXButton", title: "Different control", frame: rowFrame)
        var controls = ["target": original, "hit": original, "first": original, "fresh": original,
                        "neighbor": neighbor, "overlay": overlay]
        var parents = ["target": "tree", "hit": "tree", "first": "tree", "fresh": "tree",
                       "neighbor": "tree", "overlay": "tree"]
        func matches(_ siblings: [String] = ["first", "neighbor"], fresh: String = "fresh") -> Bool {
            func childAtIndex(_ owner: String, _ index: Int) -> String? {
                owner == "tree" && index == 0 ? fresh : nil
            }
            return NativeRecreatedChildHit.matches(
                "target", hit: "hit", at: CGPoint(x: rowFrame.midX, y: rowFrame.midY), same: ==,
                control: { controls[$0] }, parent: { parents[$0] }, children: { _ in siblings },
                childAtIndex: childAtIndex, frame: { controls[$0]?.frame })
        }
        XCTAssertTrue(matches(), "The same live row can be returned under newly created AX references")
        XCTAssertFalse(matches(["first", "neighbor", "overlay"]), "Overlapping sibling controls remain ambiguous")
        XCTAssertFalse(matches(fresh: "first"), "A stable enumerated reference does not prove recreation")
        XCTAssertFalse(matches(["first", "unmeasurable"]), "Missing sibling geometry leaves the slot unconfirmed")
        parents["hit"] = "another tree"
        XCTAssertFalse(matches())
        parents["hit"] = "tree"
        controls["hit"] = neighbor
        XCTAssertFalse(matches(), "Matching titles must not redirect input to a different row")
        controls["hit"] = original
        controls["target"] = nil
        XCTAssertFalse(matches(), "A replacement at the same slot cannot revive a dead target")
    }
}
