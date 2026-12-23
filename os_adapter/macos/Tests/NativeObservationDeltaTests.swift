// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import XCTest
@testable import ComputerUseDriver

final class NativeObservationDeltaTests: XCTestCase {
    private typealias Encoding = NativeObservationEncoding
    private typealias Record = [String: Any]
    private let delta = NativeObservationDelta()

    private func frame(
        _ id: Int, base: Int? = nil, root: String = "root", session: String = "session", order: [Int] = Array(0..<64),
        changeAll: Bool = false
    ) throws -> Data {
        let nodes = order.map { index in
            let text = String(repeating: "界面🙂", count: 400) + ((index == 3 || changeAll) ? "-\(id)" : "")
            return Encoding.PublishedNode(
                id: "row-\(index)",
                properties: [.field(.init(namespace: "macos.ax", name: "AXTitle", value: Encoding.scalar(text)))])
        }
        let reply = Encoding.Publication(
            session: session, roots: [root], nodes: nodes, read: ["intervalNs": [id, id + 1]],
            metadataValues: [Encoding.scalar("live-\(id)")], observationBase: base)
        return try XCTUnwrap(
            NativeObservationLine.encode(reply, id: Int64(id), session: session, version: 6, delta: delta))
    }

    private func result(_ data: Data) throws -> Record {
        let envelope = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? Record)
        return try XCTUnwrap(envelope["result"] as? Record)
    }

    func testDeltaReconstructsExactCurrentLineIncludingReorderInsertionRemovalAndMetadata() throws {
        let first = try frame(1, base: 0)
        let order = [34, 400] + (0..<64).filter { $0 != 3 && $0 != 34 && $0 != 21 } + [3]
        let next = try frame(2, base: 1, order: order)
        let frameBody = try result(next)
        XCTAssertEqual(frameBody["kind"] as? String, "macosObservationDelta")
        XCTAssertEqual(frameBody["base"] as? Int, 1)
        XCTAssertTrue(next.starts(with: "{\"id\":2,\"result\":{\"base\":1,".utf8))
        let expected = try frame(2, order: order)
        XCTAssertLessThan(next.count, expected.count / 3)
        let literal = try XCTUnwrap(Data(base64Encoded: try XCTUnwrap(frameBody["literal"] as? String)))
        let copies = try XCTUnwrap(frameBody["copies"] as? [[Int]])
        var cursor = 0
        var rebuilt = Data()
        for entry in copies {
            let end = cursor + entry[0]
            rebuilt.append(literal[cursor..<end])
            cursor = end
            rebuilt.append(first[entry[1]..<(entry[1] + entry[2])])
        }
        rebuilt.append(literal[cursor...])
        XCTAssertEqual(rebuilt.count, frameBody["size"] as? Int)
        rebuilt.append(10)
        XCTAssertEqual(rebuilt, expected)
    }

    func testUnrequestedDroppedSmallDifferentRootAndSessionResponsesAreSelfContained() throws {
        let first = try frame(1, base: 0)
        XCTAssertEqual(first, try frame(1))
        XCTAssertEqual(try frame(2), try frame(2, base: 0))
        _ = try frame(3, base: 2)
        // A cancelled client might never have accepted the third reply.
        XCTAssertEqual(try frame(4, base: 2), try frame(4))
        XCTAssertEqual(try frame(5, base: 4, root: "other"), try frame(5, root: "other"))
        XCTAssertEqual(
            try frame(6, base: 5, root: "other", session: "abc"), try frame(6, root: "other", session: "abc"))
        XCTAssertEqual(try frame(7, base: 0, order: [1]), try frame(7, order: [1]))
        XCTAssertEqual(try frame(8, base: 7, order: [1]), try frame(8, order: [1]))
        XCTAssertEqual(try frame(9, base: 8, order: Array(100..<164)), try frame(9, order: Array(100..<164)))
    }

    func testOnlyANonNegativeIntegerSelectsAnOptionalObservationBase() throws {
        var query: Record = ["kind": "nodes", "fields": ["AXRole"], "maxNodes": 100, "maxDepth": 8]
        for value in [0, 1, 2034] {
            query["observationBase"] = value
            XCTAssertNoThrow(try NativeInspectQuery(query))
        }
        for value: Any in [-1, true, 0.5, "42", NSNull()] {
            query["observationBase"] = value
            XCTAssertThrowsError(try NativeInspectQuery(query))
        }
    }
}
