// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import XCTest
@testable import ComputerUseDriver

final class NativeInspectQueryResultRowsTests: XCTestCase {
    private let nodes: [String: Any] = [
        "kind": "nodes", "fields": ["AXRole"], "maxNodes": 100, "maxDepth": 8,
    ]

    func testNodeQueriesDecodeWithAndWithoutAResultRowSettlingBudget() throws {
        func budget(in query: [String: Any]) throws -> Int? {
            guard case .nodes(_, _, _, _, _, _, _, _, _, _, _, _, let budget, _) = try NativeInspectQuery(query) else {
                XCTFail("Expected a nodes query")
                return nil
            }
            return budget
        }

        XCTAssertNil(try budget(in: nodes))
        for expected in [1, 700, 1850] {
            var query = nodes
            query["settleResultRowsMs"] = expected
            XCTAssertEqual(try budget(in: query), expected)
        }
    }

    func testOnlyNodeQueriesAcceptABoundedIntegerResultRowSettlingBudget() {
        for budget: Any in [0, 1851, -1, 12.5, true, "700", NSNull()] {
            var query = nodes
            query["settleResultRowsMs"] = budget
            XCTAssertThrowsError(try NativeInspectQuery(query)) { error in
                XCTAssertEqual((error as? DriverError)?.code, .invalidRequest)
            }
        }
        let relation: [String: Any] = [
            "kind": "relation", "property": "AXChildren", "cursor": NSNull(), "limit": 1,
            "settleResultRowsMs": 700,
        ]
        XCTAssertThrowsError(try NativeInspectQuery(relation)) { error in
            XCTAssertEqual((error as? DriverError)?.code, .invalidRequest)
        }
    }
}
