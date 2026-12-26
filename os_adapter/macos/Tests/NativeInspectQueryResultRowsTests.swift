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
            guard case .nodes(_, _, _, _, _, _, _, _, _, _, _, _, let budget, _, _) = try NativeInspectQuery(query) else {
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

    func testVisibleReadRequiresAnExplicitWindowAndNoActionCollection() throws {
        var query = nodes
        query["visibleOnly"] = true
        XCTAssertThrowsError(try NativeInspectQuery(query))
        query["actionDetail"] = "none"
        query["focusedElement"] = true
        guard case .nodes(_, _, _, _, _, _, _, _, _, _, _, _, _, _, .explicit) = try NativeInspectQuery(query) else {
            return XCTFail("Expected a visible window")
        }
        query["visibleOnly"] = 1
        XCTAssertThrowsError(try NativeInspectQuery(query))
        query["visibleOnly"] = true
        query["focusedElement"] = false
        XCTAssertThrowsError(try NativeInspectQuery(query))
    }

    func testNameLookupRequiresAVisibleWindowWithoutFeedbackShortcuts() throws {
        var query = nodes
        query["viewportLookup"] = true
        XCTAssertThrowsError(try NativeInspectQuery(query))
        query["visibleOnly"] = true
        query["actionDetail"] = "none"
        query["focusedElement"] = true
        XCTAssertNoThrow(try NativeInspectQuery(query))
        query["viewportFeedback"] = true
        XCTAssertThrowsError(try NativeInspectQuery(query))
        query["viewportFeedback"] = false
        query["viewportLookup"] = 1
        XCTAssertThrowsError(try NativeInspectQuery(query))
    }

    func testFeedbackRequestsRequireAVisibleWindow() {
        var query = nodes
        query["viewportFeedback"] = true
        XCTAssertThrowsError(try NativeInspectQuery(query))
        query["visibleOnly"] = true
        query["actionDetail"] = "none"
        query["focusedElement"] = true
        guard case .nodes(_, _, _, _, _, _, _, _, _, _, _, _, _, _, .feedback) = try? NativeInspectQuery(query) else {
            return XCTFail("The foreground feedback profile was lost")
        }
        query["viewportFeedback"] = 1
        XCTAssertThrowsError(try NativeInspectQuery(query))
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
