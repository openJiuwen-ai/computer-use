// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class VisibleWindowTextTests: XCTestCase {
    @MainActor func testEmptyNativeFieldsRetainShortTextOnTheirOwnProxy() throws {
        let element = AXUIElementCreateApplication(getpid())
        let scope = VisibleWindow.Scope(viewport: .infinite, displays: [])
        let slot = VisibleWindow.Slot(element, parent: 1, scope: scope)
        var calls = 0, missing = AXError.attributeUnsupported
        let subrole = try XCTUnwrap(AXValueCreate(.axError, &missing))
        let api = AXTextContentReader.API(
            names: { _ in (.success, [kAXStringForRangeParameterizedAttribute] as CFArray) },
            string: { target, range in
                XCTAssertTrue(CFEqual(target, element))
                XCTAssertEqual(range.location, 0)
                XCTAssertEqual(range.length, 4)
                return (.success, "台🪁历" as CFString)
            }, count: { _ in calls += 1; return (.success, NSNumber(value: 4)) })
        for role in [kAXIncrementorRole, kAXStaticTextRole] {
            let rows = try slot.rangeText(role: role, value: "" as NSString, subrole: subrole, api: api) { true }
            let result = rows.first { ($0["key"] as? [String]) == ["macos.ax", "AXStringForRange"] }
            XCTAssertEqual((result?["value"] as? [String: Any])?["data"] as? String, "台🪁历")
        }
        XCTAssertEqual(calls, 4)
        let web = VisibleWindow.Slot(element, parent: 1, scope: scope, inWeb: true)
        for (item, role, value, sub, budget) in [
            (web, "AXStaticText", "", "AXUnknown", true),
            (slot, "AXStaticText", "already visible", "AXUnknown", true),
            (slot, "AXGroup", "", "AXUnknown", true),
            (slot, "AXIncrementor", "", "AXSecureTextField", true),
            (slot, "AXIncrementor", "", "AXUnknown", false)
        ] {
            let result = try item.rangeText(role: role, value: value as NSString, subrole: sub as NSString, api: api) { budget }
            XCTAssertTrue(result.isEmpty)
        }
        XCTAssertEqual(calls, 4, "Unrelated, secure and web nodes must not query for text")
    }
}
