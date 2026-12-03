// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor
final class AXBatchedRelationTests: XCTestCase {
    func testBatchReuseAndFallbackReadTheRelationshipAtMostOnce() throws {
        let source = AXUIElementCreateApplication(780)
        let parent = AXUIElementCreateApplication(781)
        let variants: [(status: AXError, slot: Any?, lookup: Bool, fallback: Bool)] = [
            (.success, parent, false, false),
            (.success, NSNull(), true, false),
            (.success, nil, true, true),
            (.notImplemented, nil, true, true),
            (.attributeUnsupported, nil, true, true),
        ]
        for variant in variants {
            var attributeCalls = [String]()
            var relationCalls = [String]()
            let batch = try AXAttributeReader.read(
                source, fields: ["AXRole"], batchOnlyFields: ["AXParent"],
                api: .init(batch: { _, fields in
                    XCTAssertEqual(fields, ["AXRole", "AXParent"])
                    var values: [Any] = ["AXLink"]
                    if let slot = variant.slot { values.append(slot) }
                    return (variant.status, variant.status == .success ? values as CFArray : nil)
                }, single: { _, field in
                    attributeCalls.append(field)
                    return (.success, "AXLink" as CFString)
                }), withinBudget: { true })
            let cached = batch.fields.first { $0.name == "AXParent" }?.batchedElement
            let reader = AXRelationReader(api: .init(single: { _, key in
                relationCalls.append(key)
                return (.success, parent)
            }))
            let read = try reader.read(
                source, source: "node", property: "AXParent", limit: 1, liveBatchValue: cached)
            guard case .page(let page) = read else { return XCTFail("missing parent relation") }
            XCTAssertEqual(page.targets.count, 1)
            XCTAssertTrue(page.targets.first.map { CFEqual($0, parent) } == true)
            XCTAssertEqual(attributeCalls, variant.fallback ? ["AXRole"] : [])
            XCTAssertEqual(relationCalls, variant.lookup ? ["AXParent"] : [])
        }
    }

    func testExplicitFieldKeepsItsFallbackAndBatchOnlyDoesNotStartARead() throws {
        let source = AXUIElementCreateApplication(780)
        var batchCalls = [[String]]()
        var singleCalls = [String]()
        let api = AXAttributeReader.API(batch: { _, fields in
            batchCalls.append(fields)
            return (.notImplemented, nil)
        }, single: { _, field in
            singleCalls.append(field)
            return (.noValue, nil)
        })
        let empty = try AXAttributeReader.read(
            source, fields: [], batchOnlyFields: ["AXParent"], api: api, withinBudget: { true })
        XCTAssertFalse(empty.queried)
        XCTAssertTrue(empty.fields.isEmpty)
        _ = try AXAttributeReader.read(
            source, fields: ["AXParent"], batchOnlyFields: ["AXParent", "AXWindow"],
            api: api, withinBudget: { true })
        XCTAssertEqual(batchCalls, [["AXParent", "AXWindow"]])
        XCTAssertEqual(singleCalls, ["AXParent"])
    }
}
