// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeClickExposurePreparationTests: XCTestCase {
    func testAddressedRevealCanExposeOnlyPartOfALargeTarget() {
        let viewport = CGRect(x: 10, y: 20, width: 80, height: 40)
        let large = viewport.insetBy(dx: -30, dy: -40)
        XCTAssertTrue(NativeClickClippedLeaf.exposed(frame: large, clipped: viewport, viewport: viewport,
                                                     previouslyOutside: true))
        XCTAssertFalse(NativeClickClippedLeaf.exposed(frame: large, clipped: .null, viewport: viewport,
                                                      previouslyOutside: true))
        XCTAssertFalse(NativeClickClippedLeaf.exposed(frame: large, clipped: viewport, viewport: viewport,
                                                      previouslyOutside: false))
    }

    @MainActor func testClippedLeafCanPrepareItsReceiverAfterExactExposure() throws {
        let object = AXUIElementCreateApplication(getpid())
        let clipped = NativeClickClippedLeaf(
            region: object, passiveAncestor: object, viewport: .zero, edge: .top, window: 827, pid: getpid())
        let needsPreparation = NativeClickPreparationPipeline.needsExposedReceiverPreparation

        XCTAssertEqual(clipped.offer.preparationOptions, ["background"])
        XCTAssertTrue(clipped.offer.requiresExactElementHit)
        XCTAssertTrue(needsPreparation(clipped.offer, false, true))
        XCTAssertFalse(needsPreparation(clipped.offer, false, false))

        let continuation = NativeClickClippedLeaf.continuationOffer(ready: true)
        XCTAssertFalse(needsPreparation(continuation, false, true))
        XCTAssertTrue(needsPreparation(continuation, true, true))
    }

    @MainActor func testRevealedToggleAcceptsItsProvedLabelAndRejectsCoarseOrCompetingHits() {
        func canClick(_ basis: NativeElementHitSelection.Basis, role: String = kAXRadioButtonRole,
                      plain: Bool = true, exact: Bool = false, hasMember: Bool = false) -> Bool {
            NativeElementPointerUnit.allowsDispatchBasis(
                basis, requirement: .contentReceiver, exactOriginalHit: exact, hasMember: hasMember,
                hitRequirement: .afterReveal(role: role, plainClick: plain))
        }

        XCTAssertTrue(canClick(.exactHit, exact: true))
        XCTAssertTrue(canClick(.ownedControlPart))
        XCTAssertTrue(canClick(.ownedControlPart, role: kAXCheckBoxRole))
        XCTAssertFalse(canClick(.rejected))
        XCTAssertFalse(canClick(.localChildRegion))
        XCTAssertFalse(canClick(.ownedControlPart, role: kAXButtonRole))
        XCTAssertFalse(canClick(.ownedControlPart, plain: false))
        XCTAssertFalse(canClick(.ownedControlPart, hasMember: true))
        XCTAssertFalse(canClick(.exactHit))
        XCTAssertFalse(NativeElementPointerUnit.HitRequirement.revealedToggle.permitsServiceCellPart)
        XCTAssertTrue(NativeElementPointerUnit.HitRequirement.ordinary.permitsServiceCellPart)
    }

    func testRevealedToggleProofRequiresItsCurrentWrappingLabel() {
        func ownsHit(_ hit: Int, role: String = kAXRadioButtonRole, title: Int? = 1) -> Bool {
            let roles = [role, kAXGroupRole, kAXStaticTextRole, kAXGroupRole]
            let parents: [Int?] = [1, nil, 0, nil]
            return NativeOwnedElementHit.matches(
                0, hit: hit, frame: .zero, plainClick: true, same: ==,
                role: { roles[$0] }, parent: { parents[$0] }, inWindow: { _ in true },
                passive: { _, _ in true }, hitFrame: { _ in .zero },
                webControlLabel: { _ in title }, requiresToggleLabel: true)
        }

        XCTAssertTrue(ownsHit(1))
        XCTAssertFalse(ownsHit(1, title: nil))
        XCTAssertFalse(ownsHit(3, title: 3))
        XCTAssertFalse(ownsHit(2, role: kAXButtonRole))
    }
}
