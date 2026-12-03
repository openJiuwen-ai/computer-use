// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeInlineListRowHitTests: XCTestCase {
    func testCompetingMenuButtonInFrontOfRowNeverBecomesTheOriginalRow() throws {
        typealias Hit = NativeElementHitSelection
        let row = CGRect(x: -1169, y: 418, width: 330, height: 30)
        let menu = CGRect(x: -1179, y: 417, width: 346, height: 32)
        let candidates = Hit.candidates(bounds: row, activationPoint: nil)
        // The Qt inline list and the unrelated hit may also be siblings of the same native window.
        let result = try XCTUnwrap(Hit.select(candidates, canContinue: { _ in true }) { candidate in
            XCTAssertTrue(menu.contains(candidate.point))
            return Hit.Observation(evidence: .result(.success, relation: .otherControl), hit: "menu", foreground: true)
        })
        XCTAssertEqual(result.basis, .rejected)
        XCTAssertEqual(result.observation.hit, "menu")
    }

    func testExposedPointOnOriginalRowStillWorksAfterItsCenterHitsAnotherControl() throws {
        typealias Hit = NativeElementHitSelection
        let row = CGRect(x: 40, y: 60, width: 330, height: 30)
        let centerCover = CGRect(x: row.midX - 50, y: row.minY, width: 100, height: row.height)
        let result = try XCTUnwrap(Hit.select(Hit.candidates(bounds: row, activationPoint: nil),
                                              canContinue: { _ in true }) { candidate in
            if centerCover.contains(candidate.point) {
                return Hit.Observation(evidence: .result(.success, relation: .otherControl), hit: "menu", foreground: true)
            }
            return Hit.Observation(evidence: .result(.success, relation: .target), hit: "row", foreground: true)
        })
        XCTAssertEqual(result.basis, .exactHit)
        XCTAssertEqual(result.observation.hit, "row")
        XCTAssertFalse(centerCover.contains(result.candidate.point))
    }
}
