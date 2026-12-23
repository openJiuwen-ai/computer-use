// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import XCTest
@testable import ComputerUseDriver

final class NativeObservationIssueWireTests: XCTestCase {
    private typealias Encoding = NativeObservationEncoding
    private typealias Record = Encoding.Record

    private func encode(
        _ entries: [Encoding.Read], _ metadata: NativeReadMetadataPool
    ) throws -> [Int?] {
        let fields = entries.enumerated().map { index, entry in
            Encoding.Property.field(.init(namespace: "macos.ax", name: "AXField\(index)",
                                          value: nil, state: "unsupported", read: entry))
        }
        let observation = Encoding.Publication(
            session: "session", roots: ["root"], nodes: [.init(id: "root", properties: fields)],
            read: ["intervalNs": [1, 2]], metadataValues: metadata.values)
        let line = try XCTUnwrap(NativeObservationLine.encode(observation, id: 1, session: "session", version: 1))
        let envelope = try XCTUnwrap(JSONSerialization.jsonObject(with: line) as? Record)
        var result = try XCTUnwrap(envelope["result"] as? Record)
        let shared = result.removeValue(forKey: "readMetadata") as? [Record] ?? []
        var nodes = try XCTUnwrap(result["nodes"] as? [Record])
        var properties = try XCTUnwrap(nodes[0]["properties"] as? [Record])
        let markers = properties.map { ($0["read"] as? [String: Int])?["metadataRead"] }
        for (index, marker) in markers.enumerated() {
            guard let marker else { continue }
            properties[index]["read"] = try XCTUnwrap(shared.indices.contains(marker) ? shared[marker] : nil)
        }
        XCTAssertEqual(Set(markers.compactMap { $0 }), Set(shared.indices))
        nodes[0]["properties"] = properties
        result["nodes"] = nodes
        XCTAssertEqual(result as NSDictionary, observation.record() as NSDictionary)
        return markers
    }

    private func fieldIssue(
        _ detail: String, _ metadata: inout NativeReadMetadataPool, extra: Record = [:]
    ) throws -> Encoding.FieldIssueTemplate {
        var status = extra
        status["state"] = "unsupported"
        status["detail"] = detail
        let evidence = metadata.encodeFieldIssue(status) { Encoding.issue(status) }
        guard case .template(let template) = evidence else {
            return try XCTUnwrap(nil, "Status did not produce a field issue template")
        }
        return template
    }

    func testRepeatedIssueSharesOnlyItsWholeReadWithDistinctRelationAndBatchEvidence() throws {
        var metadata = NativeReadMetadataPool()
        let issue = try fieldIssue("not supported", &metadata)
        let rare = try fieldIssue("different reason", &metadata)
        let owner = metadata.batchOwnerReference("root")
        let batch = metadata.publishBatch(owner: owner, index: 2,
                                          issues: .template(issue))
        let relation = metadata.encodeRelationRead(["complete": true], source: ["state": "complete", "offset": 0])
        let entries: [Encoding.Read] = [
            .issueTemplate(issue), .issueTemplate(rare), batch, relation, .issueTemplate(issue),
            .issueTemplate(rare), relation, .issueTemplate(issue), relation
        ]
        let ids = try encode(entries, metadata)
        XCTAssertNotNil(ids[0])
        XCTAssertNotNil(ids[3])
        XCTAssertNotEqual(ids[0], ids[3])
        XCTAssertEqual(ids, [ids[0], nil, nil, ids[3], ids[0], nil, ids[3], ids[0], ids[3]])
    }

    func testBatchOccurrencesDoNotCountAsStandaloneReadsAndReferencesRemainInline() throws {
        var metadata = NativeReadMetadataPool()
        let rare = try fieldIssue("rare", &metadata)
        let owner = metadata.batchOwnerReference("root")
        let batch = metadata.publishBatch(owner: owner, index: 1, issues: .template(rare))
        let referenced = try fieldIssue("has native ref", &metadata, extra: [
            "wrappedNativeValue": Encoding.value("AXUIElement", ["ref": "root"])
        ])
        let continuation = try fieldIssue("partial", &metadata, extra: ["cursor": 3])
        let entries: [Encoding.Read] = [batch, .issueTemplate(rare), .issueTemplate(rare)]
            + [Encoding.Read](repeating: .issueTemplate(referenced), count: 3)
            + [Encoding.Read](repeating: .issueTemplate(continuation), count: 3)
        XCTAssertEqual(try encode(entries, metadata), [Int?](repeating: nil, count: entries.count))
    }

    func testSharedReadDoesNotTakeExpansionNeededByExistingMetadata() throws {
        var metadata = NativeReadMetadataPool()
        let issue = try fieldIssue("not supported", &metadata)
        let read = metadata.encodeRead(["details": [
            ["large", Encoding.scalar(String(repeating: "x", count: 4096))],
        ] as [[Any]]])
        let entries = [Encoding.Read](repeating: .record(read), count: 1600)
            + [Encoding.Read](repeating: .issueTemplate(issue), count: 3)
        XCTAssertTrue(try encode(entries, metadata).allSatisfy { $0 == nil })
    }

    func testInlineCollectionsDoNotConsumeThePythonSharedReadBudget() throws {
        var metadata = NativeReadMetadataPool()
        let issue = try fieldIssue("not supported", &metadata)
        // Indexes into metadataValues do not copy Python repr. This array
        // contains 4 KiB of owned text, not 32 KiB of escaped read metadata.
        let value = Encoding.scalar(["names": [String(repeating: "x", count: 4096)]])
        let read = metadata.encodeRead(["details": [["catalogue", value]] as [[Any]]])
        let entries = [Encoding.Read](repeating: .record(read), count: 1600)
            + [Encoding.Read](repeating: .issueTemplate(issue), count: 3)
        let slots = try encode(entries, metadata)
        XCTAssertTrue(slots.dropLast(3).allSatisfy { $0 == nil })
        XCTAssertEqual(Array(slots.suffix(3)), [0, 0, 0])
    }

    func testOwnedCollectionsStillReserveEachMetadataExpansion() throws {
        var metadata = NativeReadMetadataPool()
        let issue = try fieldIssue("not supported", &metadata)
        let value = Encoding.scalar(["names": [String(repeating: "x", count: 32768)]])
        let read = metadata.encodeRead(["details": [["catalogue", value]] as [[Any]]])
        let entries = [Encoding.Read](repeating: .record(read), count: 1600)
            + [Encoding.Read](repeating: .issueTemplate(issue), count: 3)
        XCTAssertTrue(try encode(entries, metadata).allSatisfy { $0 == nil })
    }
}
