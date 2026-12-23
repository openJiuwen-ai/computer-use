// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class AXAttributeProfileTests: XCTestCase {
    func testIncompleteCatalogueCannotRetireAPositionalCell() throws {
        let row = "AXRowIndexRange", column = "AXColumnIndexRange"
        let identity = ElementIdentity(facts: .init(values: ["AXRole": "AXCell", row: "3:1", column: "7:1"]))
        var range = CFRange(location: 3, length: 1)
        let position = try XCTUnwrap(AXValueCreate(.cfRange, &range))
        let fields = ElementIdentity.keys.filter { $0 != column }
        let raw: [Any] = fields.map { key in
            if key == row { return position }
            if key == "AXRole" { return "AXCell" }
            return NSNull()
        }
        func sample(_ names: [Any], status: AXError = .success) throws -> ElementIdentity.Facts {
            let catalogue = AXFactEncoding.AttributeCatalogue(status: status, raw: names as CFArray)
            let positions = AXIdentity.positionRequest(ElementIdentity.keys, declared: catalogue.declared)
            let result = AXIdentity.fromObservationBatch(
                status: .success, raw: raw as CFArray, fields: fields,
                catalogueStatus: catalogue.status, requested: positions)
            return try XCTUnwrap(result?.value)
        }
        let broken = try sample([row, ""])
        XCTAssertEqual(broken.values[row], "3:1")
        XCTAssertTrue(broken.absent.isEmpty)
        XCTAssertEqual(identity.check(broken), .unavailable)
        XCTAssertNotNil(identity.refining(with: ElementIdentity(facts: broken)))
        for unknown in [try sample([NSNull()]), try sample([row], status: .cannotComplete)] {
            XCTAssertTrue(unknown.absent.isEmpty)
            XCTAssertEqual(identity.check(unknown), .unavailable)
        }
        let complete = try sample([row])
        XCTAssertEqual(complete.absent, [column])
        XCTAssertEqual(identity.check(complete), .changed)
        XCTAssertNil(identity.refining(with: ElementIdentity(facts: complete)))
    }

    func testFieldAndRelationQueriesPreserveTheOriginalAttributeCatalogue() {
        let names = ["AXRows", "AXValue", "AXRows", "AXTitle"]
        let catalogue = AXFactEncoding.AttributeCatalogue(status: .success, raw: names as CFArray)
        XCTAssertNil(catalogue.failures(["AXValue"])["AXValue"])
        XCTAssertEqual(catalogue.failures(["AXTitle", "AXIndex"])["AXIndex"]?["state"] as? String, "unsupported")
        XCTAssertTrue(catalogue.failures(["AXRows"]).isEmpty)
        XCTAssertEqual(catalogue.raw as? [String], names)
        let validEmpty = AXFactEncoding.AttributeCatalogue(status: .success, raw: [] as CFArray)
        XCTAssertEqual(validEmpty.failures(["AXRows"])["AXRows"]?["state"] as? String, "unsupported")
        for invalid in [
            AXFactEncoding.AttributeCatalogue(status: .success, raw: ["AXRows", ""] as CFArray),
            .init(status: .success, raw: ["AXRows", NSNull()] as CFArray),
            .init(status: .success, raw: nil),
            .init(status: .cannotComplete, raw: names as CFArray),
        ] {
            XCTAssertEqual(invalid.failures(["AXRows"])["AXRows"]?["state"] as? String, "error")
            XCTAssertEqual(invalid.failures(["AXIndex"])["AXIndex"]?["state"] as? String, "error")
        }
    }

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
