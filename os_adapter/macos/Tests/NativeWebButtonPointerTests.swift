// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeWebButtonPointerTests: XCTestCase {
    private let button = NativeAddressedPointerReceiver(role: kAXButtonRole, actions: [kAXPressAction])

    @MainActor func testRendererButtonKeepsItsAddressOnExactAndOwnedHits() throws {
        try assertAddressedButton("left", basis: .exactHit)
        try assertAddressedButton("left", basis: .ownedControlPart)
    }

    @MainActor func testBackgroundPressCoversRendererButtonsAndTheirOwnedCaptions() throws {
        func qualifies(_ hit: NativeAddressedPointerReceiver.Qualification?, foreground: Bool = false,
                       menu: Bool = false) -> Bool {
            let facts = NativeElementControl.ActionFacts(
                role: kAXButtonRole, actions: [.init(name: kAXPressAction, description: nil)],
                enabled: true, applicationMenuContext: menu, foreground: foreground)
            return SampleNativeClickOffersPass.backgroundButtonPress(hit, facts)
        }
        for basis in [NativeElementHitSelection.Basis.exactHit, .ownedControlPart] {
            let hit = try XCTUnwrap(button.retainedElementQualification(
                basis: basis, preparation: .geometryReady, exactOriginalHit: basis == .exactHit,
                popup: false, mouseButton: "left", rendererButton: { true }))
            XCTAssertTrue(qualifies(hit))
            XCTAssertFalse(qualifies(hit, foreground: true))
            XCTAssertFalse(qualifies(hit, menu: true))
        }
        let unproved = button.retainedElementQualification(
            basis: .ownedControlPart, preparation: .geometryReady, exactOriginalHit: false,
            popup: false, mouseButton: "left", rendererButton: { false })
        XCTAssertFalse(qualifies(unproved))
    }

    @MainActor func testRendererRightClickKeepsAddressWithoutSelectingWindow() throws {
        try assertAddressedButton("right", basis: .exactHit)
        try assertAddressedButton("right", basis: .ownedControlPart)
    }

    @MainActor func testRendererMiddleClickKeepsAddressWithoutSelectingWindow() throws {
        try assertAddressedButton("middle", basis: .exactHit)
        try assertAddressedButton("middle", basis: .ownedControlPart)
    }

    @MainActor private func assertAddressedButton(
        _ mouseButton: String, basis: NativeElementHitSelection.Basis
    ) throws {
        let exact = basis == .exactHit
        let receiver = try XCTUnwrap(button.retainedElementQualification(
            basis: basis, preparation: .geometryReady, exactOriginalHit: exact, popup: false,
            mouseButton: mouseButton, rendererButton: { true }))
        XCTAssertEqual(receiver, .rendererButtonPoint)
        let requirement = try XCTUnwrap(receiver.requirement(captured: false))
        XCTAssertEqual(requirement, .addressedWindow)
        XCTAssertTrue(NativePointerReadiness.ready(
            kind: .click, foreground: false, windowKind: .keyRequiring, focus: .otherWindow,
            backgroundPrepared: false, requirement: requirement))
        XCTAssertTrue(NativeElementPointerUnit.allowsDispatchBasis(
            basis, requirement: requirement, exactOriginalHit: exact, hasMember: false))
    }

    func testUnknownProviderAndOtherHitsPreserveTheirOwnReceiverRules() {
        XCTAssertEqual(button.retainedElementQualification(
            basis: .exactHit, preparation: .geometryReady, exactOriginalHit: true, popup: false, mouseButton: "left",
            rendererButton: { false }), .declaredInteraction)
        for basis in [NativeElementHitSelection.Basis.rejected, .coarseAncestorGeometry, .exactHit] {
            let receiver = button.retainedElementQualification(
                basis: basis, preparation: .foreground, exactOriginalHit: false, popup: false, mouseButton: "left",
                rendererButton: { XCTFail("a different hit cannot qualify the renderer"); return true })
            XCTAssertNotEqual(receiver, .rendererButtonPoint)
        }
        XCTAssertEqual(button.retainedElementQualification(
            basis: .exactHit, preparation: .geometryReady, exactOriginalHit: true, popup: true, mouseButton: "left",
            rendererButton: { XCTFail("popup qualification is independent"); return true }), .declaredInteraction)
    }

    func testOnlyAReadyAddressedOfferPublishesTheWindowPreference() {
        for admission in [NativeClickContract.Admission.ready, .preparationRequired, .insufficientEvidence] {
            var offer = NativeClickContract(routeFamily: "macos.windowDirected.v1", delivery: .windowDirected,
                admission: admission, reason: nil, preparationOptions: [])
            XCTAssertEqual(offer.wire["preferenceProfile"] as? String, "default")
            offer.prefersReadyWindowDirected = true
            XCTAssertEqual(offer.wire["preferenceProfile"] as? String,
                admission == .ready ? "windowDirectedPreferred" : "default")
        }
    }
}
