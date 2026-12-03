// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import XCTest
@testable import ComputerUseDriver

final class NativeObservationRelationWireTests: XCTestCase {
    func testRepeatedRelationReadUsesExistingWirePoolWithoutChangingProperties() throws {
        var metadata = NativeReadMetadataPool()
        let complete = metadata.encodeRelationRead(
            ["complete": true], source: ["state": "complete", "offset": 0])
        let incomplete = metadata.encodeRelationRead(
            ["complete": false], source: ["state": "unavailable", "offset": 0])
        let nested = metadata.encodeRelationRead(
            ["complete": true], source: ["unexpected": ["ref": "native-reference"]])

        func relation(_ name: String, target: String, read: NativeObservationEncoding.Read) ->
            NativeObservationEncoding.Property
        {
            .field(.init(namespace: "macos.ax", name: name,
                         value: NativeObservationEncoding.value("AXUIElement", ["ref": target]), read: read))
        }

        let node = NativeObservationEncoding.PublishedNode(id: "root", properties: [
            relation("AXChildren", target: "child", read: complete),
            relation("AXWindow", target: "window", read: complete),
            relation("AXParent", target: "parent", read: complete),
            relation("AXRows", target: "row", read: incomplete),
            relation("AXVisibleRows", target: "row", read: nested),
            relation("AXSelectedRows", target: "row", read: nested),
            relation("AXLinkedUIElements", target: "row", read: nested),
        ])
        let observation = NativeObservationEncoding.Publication(
            session: "session", roots: ["root"], nodes: [node],
            read: ["intervalNs": [1, 2]], metadataValues: metadata.values)
        let line = try XCTUnwrap(NativeObservationLine.encode(observation, id: 1, session: "session", version: 1))
        let envelope = try XCTUnwrap(JSONSerialization.jsonObject(with: line) as? [String: Any])
        var result = try XCTUnwrap(envelope["result"] as? [String: Any])
        let reads = try XCTUnwrap(result.removeValue(forKey: "readMetadata") as? [[String: Any]])
        XCTAssertEqual(reads.count, 1)
        var nodes = try XCTUnwrap(result["nodes"] as? [[String: Any]])
        var properties = try XCTUnwrap(nodes[0]["properties"] as? [[String: Any]])
        for index in properties.indices {
            let marker = (properties[index]["read"] as? [String: Int])?["metadataRead"]
            if index < 3 {
                XCTAssertEqual(marker, 0)
                properties[index]["read"] = reads[try XCTUnwrap(marker)]
            } else {
                XCTAssertNil(marker)
            }
        }
        nodes[0]["properties"] = properties
        result["nodes"] = nodes
        XCTAssertEqual(result as NSDictionary, observation.record() as NSDictionary)
    }

    func testExistingMetadataExpansionCanKeepRelationReadsInline() throws {
        var metadata = NativeReadMetadataPool()
        let relation = metadata.encodeRelationRead(["complete": true], source: ["state": "complete", "offset": 0])
        let existingRead = metadata.encodeRead(["details": [
            ["large", NativeObservationEncoding.scalar(String(repeating: "x", count: 4096))],
        ] as [[Any]]])
        let properties = (0..<1600).map { index in
            NativeObservationEncoding.Property.field(.init(
                namespace: "macos.ax", name: "AXDetail\(index)", value: nil, state: "absent", read: .record(existingRead)))
        } + ["AXParent", "AXWindow", "AXChildren"].map { name in
            NativeObservationEncoding.Property.field(.init(
                namespace: "macos.ax", name: name, value: nil, state: "absent", read: relation))
        }
        let observation = NativeObservationEncoding.Publication(
            session: "session", roots: ["root"], nodes: [.init(id: "root", properties: properties)],
            read: ["intervalNs": [1, 2]], metadataValues: metadata.values)
        let line = try XCTUnwrap(NativeObservationLine.encode(observation, id: 1, session: "session", version: 1))
        let envelope = try XCTUnwrap(JSONSerialization.jsonObject(with: line) as? [String: Any])
        let result = try XCTUnwrap(envelope["result"] as? [String: Any])
        XCTAssertNil(result["readMetadata"])
        XCTAssertEqual(result as NSDictionary, observation.record() as NSDictionary)
    }

    func testEscapedRelationTextCanKeepRepeatedReadsInline() throws {
        var metadata = NativeReadMetadataPool()
        // The Python reader charges four bytes per character of repr(entry).
        // One ASCII NUL expands to four repr characters in the decoded string.
        let text = String(repeating: "\0", count: 1_400_000)
        let relation = metadata.encodeRelationRead(
            ["complete": true], source: ["certainty": "confirmed", "detail": text, "state": "absent"])
        let properties = ["AXParent", "AXWindow", "AXChildren"].map { name in
            NativeObservationEncoding.Property.field(.init(
                namespace: "macos.ax", name: name, value: nil, state: "absent", read: relation))
        }
        let observation = NativeObservationEncoding.Publication(
            session: "session", roots: ["root"], nodes: [.init(id: "root", properties: properties)],
            read: ["intervalNs": [1, 2]], metadataValues: metadata.values)
        let line = try XCTUnwrap(NativeObservationLine.encode(observation, id: 1, session: "session", version: 1))
        let envelope = try XCTUnwrap(JSONSerialization.jsonObject(with: line) as? [String: Any])
        let result = try XCTUnwrap(envelope["result"] as? [String: Any])
        XCTAssertFalse(result.keys.contains("readMetadata"))
        XCTAssertTrue((result as NSDictionary).isEqual(to: observation.record()))
    }
}
