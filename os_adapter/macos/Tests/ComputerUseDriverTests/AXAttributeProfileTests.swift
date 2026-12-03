// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class AXAttributeProfileTests: XCTestCase {
    func testOwnerSelectionOnlySupplementsObservedMembersWithoutTheirOwnState() {
        func sample(_ relations: [String]) -> AXOwnerSelectionRead {
            var read = AXOwnerSelectionRead(fields: ["AXSelected"], followed: ["AXRows"], relations: relations)
            read.sampled("known", role: "AXRow", values: ["AXSelected": false])
            read.sampled("unknown", role: "AXRow", values: [:])
            return read
        }
        let read = sample(["AXRows"])
        XCTAssertTrue(read.considers(role: "AXTable"))
        XCTAssertTrue(read.considers(role: "AXOutline"))
        XCTAssertFalse(read.considers(role: "AXCell"))
        XCTAssertFalse(read.needsSelection(for: ["known"]))
        XCTAssertTrue(read.needsSelection(for: ["known", "unknown"]))
        XCTAssertFalse(sample(["AXRows", "AXSelectedRows"]).considers(role: "AXTable"))
    }

    func testSelectionWritabilityUsesOneProbeAtTheRequestedScope() {
        let selected = ["AXSelected"]
        XCTAssertEqual(AXAttributeProfile.selectionProbe(role: "AXOutline", isRoot: false, requested: selected)?.0,
                       "settable.AXSelectedRows")
        XCTAssertEqual(AXAttributeProfile.selectionProbe(role: "AXRow", isRoot: true, requested: selected)?.0,
                       "settable.AXSelected")
        XCTAssertNil(AXAttributeProfile.selectionProbe(role: "AXRow", isRoot: false, requested: selected))
        XCTAssertNil(AXAttributeProfile.selectionProbe(role: "AXCell", isRoot: true, requested: selected))
        XCTAssertNil(AXAttributeProfile.selectionProbe(role: "AXRow", isRoot: true, requested: ["AXTitle"]))
        XCTAssertNil(AXAttributeProfile.selectionProbe(role: "AXRow", isRoot: true,
                                                      requested: selected + ["settable.AXSelected"]))
    }
}
