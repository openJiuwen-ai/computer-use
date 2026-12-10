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
}
