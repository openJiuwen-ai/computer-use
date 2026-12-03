// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class AXTextContentReaderTests: XCTestCase {
    private let field = AXUIElementCreateApplication(1)

    func testDeclaredTextRangeCanPublishContentWithoutAXValue() throws {
        var calls = 0
        let api = AXTextContentReader.API(
            names: { _ in (.success, [kAXStringForRangeParameterizedAttribute] as CFArray) },
            string: { _, range in
                calls += 1
                XCTAssertEqual(range.location, 0)
                XCTAssertEqual(range.length, 3)
                return (.success, "汉🙂" as CFString)
            }, count: { _ in (.success, NSNumber(value: 3)) })
        for state in ["absent", "unsupported"] {
            let facts = try AXTextContentReader.read(field, values: [kAXSubroleAttribute: "AXSearchField"],
                failures: [kAXValueAttribute: ["state": state]], api: api, withinBudget: { true })
            let result = facts.first { ($0["key"] as? [String]) == ["macos.ax", "AXStringForRange"] }
            XCTAssertEqual((result?["value"] as? [String: Any])?["data"] as? String, "汉🙂")
        }
        XCTAssertEqual(calls, 2)
    }

    func testSecureOrUnclassifiedSubroleNeverReadsRange() throws {
        let api = AXTextContentReader.API(count: { _ in XCTFail("unexpected content query"); return (.failure, nil) })
        for subrole in [nil, kAXSecureTextFieldSubrole] {
            var values = [String: Any]()
            values[kAXSubroleAttribute] = subrole
            XCTAssertTrue(try AXTextContentReader.read(field, values: values, failures: [kAXValueAttribute: ["state":"unsupported"]],
                                                      api: api, withinBudget: { true }).isEmpty)
        }
    }
}
