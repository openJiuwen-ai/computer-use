// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeClickExposurePreparationTests: XCTestCase {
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
