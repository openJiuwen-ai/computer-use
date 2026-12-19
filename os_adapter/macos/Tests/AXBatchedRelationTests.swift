// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor
final class AXBatchedRelationTests: XCTestCase {
    func testPeerBatchIsOnlyForItsExactLiveQueryAndNeverSuppliesADeferredSelectionRange() throws {
        let node = AXUIElementCreateApplication(901)
        let range = kAXSelectedTextRangeAttribute
        let keys = [kAXRoleAttribute, kAXFocusedAttribute, kAXChildrenAttribute]
        var calls = 0, singles = 0
        let api = AXAttributeReader.API(
            batch: { _, fields in
                calls += 1
                XCTAssertEqual(fields, keys)
                return (.success, [kAXTextFieldRole as CFString, true as CFBoolean, [] as CFArray] as CFArray)
            },
            single: { _, key in
                XCTAssertEqual(key, range)
                singles += 1
                return (.noValue, nil)
            })
        func read(_ fields: [String], _ raw: CFArray, allowed: Bool = true) throws -> AXAttributeReader.Result {
            try AXAttributeReader.read(
                node, fields: [kAXRoleAttribute, kAXFocusedAttribute, range], batchOnlyFields: [kAXChildrenAttribute],
                api: api, deferStaticTextRange: true, packet: .init(fields: fields, raw: raw), withinBudget: { allowed }
            )
        }
        let current = [kAXStaticTextRole as CFString, false as CFBoolean, [] as CFArray] as CFArray
        XCTAssertEqual(try read(keys, current).fields.first?.value as? String, kAXStaticTextRole)
        XCTAssertEqual(calls, 0)
        XCTAssertEqual(singles, 0)
        XCTAssertEqual(try read(Array(keys.reversed()), current).fields.first?.value as? String, kAXTextFieldRole)
        XCTAssertEqual(try read(keys, [] as CFArray).fields.first?.value as? String, kAXTextFieldRole)
        XCTAssertEqual(calls, 2)
        XCTAssertEqual(singles, 2)
        XCTAssertFalse(try read(keys, current, allowed: false).queried)
        XCTAssertEqual(calls, 2)
        XCTAssertEqual(singles, 2)
    }

    func testOptionalChildProbeCannotBreakAnOtherwiseSupportedBatch() throws {
        let element = AXUIElementCreateApplication(1001)
        let ordinary = [kAXRoleAttribute, kAXWindowAttribute]
        let extra = ordinary + [kAXChildrenAttribute]
        for status: AXError in [.illegalArgument, .attributeUnsupported, .failure, .success] {
            var requests = [[String]]()
            let api = AXAttributeReader.API(
                batch: { _, fields in
                    requests.append(fields)
                    if fields == extra { return (status, [] as CFArray) }
                    return (.success, [kAXButtonRole as CFString, element] as CFArray)
                },
                single: { _, _ in
                    XCTFail("a provider may only supply these fields together")
                    return (.failure, nil)
                })
            let result = try AXAttributeReader.read(
                element, fields: [kAXRoleAttribute], batchOnlyFields: [kAXWindowAttribute, kAXChildrenAttribute],
                api: api, withinBudget: { true })
            XCTAssertEqual(result.batchFields, ordinary)
            XCTAssertEqual(requests, [extra, ordinary])
            XCTAssertEqual(result.fields.first?.value as? String, kAXButtonRole)
            XCTAssertEqual(result.fields.last?.batchedRelation?.value, element)
        }
    }

    func testMalformedBatchUsesTheFallbackWithoutReadingUnmatchedSlots() throws {
        final class ExtraValues: NSArray {
            var accesses = 0
            override var count: Int { 3 }
            override func object(at index: Int) -> Any {
                accesses += 1
                return "unused"
            }
        }
        let values = ExtraValues()
        let source = AXUIElementCreateApplication(780)
        var reads = [String]()
        let fields = try AXAttributeReader.read(
            source, fields: ["AXRole"], batchOnlyFields: ["AXWindow"],
            api: .init(batch: { _, _ in (.success, values as CFArray) }, single: { _, name in
                reads.append(name)
                return (.success, "AXButton" as CFString)
            }), withinBudget: { true })
        XCTAssertEqual(values.accesses, 0)
        XCTAssertTrue(fields.raw === values)
        XCTAssertEqual(reads, ["AXRole"])
        XCTAssertEqual(fields.fields.first?.value as? String, "AXButton")
        XCTAssertNil(fields.fields.last?.batchedRelation)
    }

    func testLiveTitleSlotPreservesDefinitiveErrorsAndRetriesIndeterminateResults() throws {
        let source = AXUIElementCreateApplication(780)
        let title = AXUIElementCreateApplication(781)
        let key = kAXTitleUIElementAttribute as String
        func slot(_ status: AXError) throws -> AXValue {
            var value = status
            return try XCTUnwrap(AXValueCreate(.axError, &value))
        }
        let variants: [(raw: Any, terminal: AXError?)] = [
            (try slot(.noValue), .noValue), (try slot(.attributeUnsupported), .attributeUnsupported),
            (try slot(.cannotComplete), nil), (try slot(.notImplemented), nil), (try slot(.failure), nil),
            (NSNull(), nil), ("word", nil), ([title], nil),
        ]
        for variant in variants {
            let batch = try AXAttributeReader.read(
                source, fields: ["AXRole"], batchOnlyFields: [key],
                api: .init(batch: { _, _ in (.success, ["AXGroup", variant.raw] as CFArray) }),
                withinBudget: { true })
            let cached = batch.fields.first { $0.name == key }?.batchedRelation
            var calls = [String]()
            let reader = AXRelationReader(api: .init(single: { _, property in
                calls.append(property)
                if let status = variant.terminal { return (status, nil) }
                return (.success, title)
            }))
            let read = try reader.read(source, source: "field", property: key, limit: 1, liveBatchValue: cached)
            if let status = variant.terminal {
                guard case .failure(let report) = read else { return XCTFail("lost the provider status") }
                var expected = AXFactEncoding.relationFailure(source: "field", property: key, error: status)
                expected["nativeAPI"] = "AXUIElementCopyMultipleAttributeValues"
                XCTAssertEqual(report as NSDictionary, expected as NSDictionary)
                XCTAssertEqual(calls, [])
            } else {
                guard case .page(let page) = read else { return XCTFail("did not recover the title") }
                XCTAssertEqual(page.nativeAPI, "AXUIElementCopyAttributeValue")
                XCTAssertTrue(page.targets.first.map { CFEqual($0, title) } == true)
                XCTAssertEqual(calls, [key])
            }
        }
    }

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
            let cached = batch.fields.first { $0.name == "AXParent" }?.batchedRelation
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

    func testMalformedAXArraysRetryTheIndividualGetterAndNeverRegisterNonElements() throws {
        let source = AXUIElementCreateApplication(790)
        let first = AXUIElementCreateApplication(791)
        let sheet = AXUIElementCreateApplication(792)
        let malformed = [first, "wrong", sheet] as CFArray
        for validFallback in [false, true] {
            var calls = 0
            let reader = AXRelationReader(api: .init(
                count: { _, _ in (.success, 3) }, range: { _, _, _ in (.success, malformed) },
                single: { _, _ in
                    calls += 1
                    return (.success, validFallback ? [first, sheet] as CFArray : malformed)
                }))
            let result = try reader.read(source, source: "root", property: kAXChildrenAttribute, limit: 8)
            XCTAssertEqual(calls, 1)
            if validFallback {
                guard case .page(let page) = result else { return XCTFail("missing independent child evidence") }
                XCTAssertEqual(page.targets.map { CFGetTypeID($0) }, [AXUIElementGetTypeID(), AXUIElementGetTypeID()])
                XCTAssertEqual(page.total, 2)
                XCTAssertEqual(page.targets.last, sheet)
                XCTAssertEqual(page.nativeAPI, "AXUIElementCopyAttributeValue")
            } else if case .page = result {
                XCTFail("malformed values must not be registered as AX targets")
            }
        }
    }

    func testMalformedTailOutsideTheRequestedPrefixDoesNotHideAnEarlierConcreteElement() throws {
        let source = AXUIElementCreateApplication(790)
        let first = AXUIElementCreateApplication(791)
        let reader = AXRelationReader(api: .init(
            count: { _, _ in (.cannotComplete, 0) },
            single: { _, _ in (.success, [first, NSNull()] as CFArray) }))
        let initial = try reader.read(source, source: "root", property: kAXChildrenAttribute, limit: 1)
        guard case .page(let page) = initial else { return XCTFail("first position should still be available") }
        XCTAssertEqual(page.targets.first, first)
        XCTAssertEqual(page.total, 2)
        let full = try reader.completeArray(source, property: kAXChildrenAttribute, limit: 2, withinBudget: { true })
        XCTAssertNil(full.value)
    }

    func testContinuationUsesTheOriginalPrefixAndOnlyProvesCoverageAfterConsistentCounts() throws {
        let source = AXUIElementCreateApplication(790)
        let first = AXUIElementCreateApplication(791)
        let second = AXUIElementCreateApplication(792)
        var order = [first, second]
        var counts = [(AXError.success, 2), (.success, 2)]
        let reader = AXRelationReader(api: .init(count: { _, _ in counts.removeFirst() }, range: { _, _, limit in
            (.success, Array(order.prefix(limit)) as CFArray)
        }))
        func read(_ cursor: String? = nil) throws -> [String: Any] {
            let result = try reader.read(source, source: "root", property: "AXChildren", limit: 1, cursor: cursor)
            guard case .page(let page) = result else { return [:] }
            let registration = reader.register(page) { .target(CFEqual($0, first) ? "first" : "second") }
            return reader.encode(page, registration: registration)
        }

        let cursor = try XCTUnwrap(read()["cursor"] as? String)
        for (after, confirmed) in [((AXError.success, 2), true), ((.success, 3), false), ((.failure, 0), false)] {
            counts = [(.success, 2), after]
            let page = try read(cursor)
            XCTAssertEqual(page["state"] as? String, "partial")
            XCTAssertEqual(page["targets"] as? [String], ["second"])
            XCTAssertEqual(page["offset"] as? Int, 1)
            XCTAssertEqual(page["total"] as? Int, 2)
            XCTAssertEqual(page["certainty"] as? String == "confirmed", confirmed)
        }
        order.reverse()
        counts = [(.success, 2), (.success, 2)]
        XCTAssertThrowsError(try read(cursor)) { error in
            XCTAssertEqual((error as? DriverError)?.code, .snapshotExpired)
        }
    }
}
