// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class AXStaticTextRangeTests: XCTestCase {
    func testBulkReadDoesNotRequestSelectionRangeFromUnfocusedStaticText() throws {
        try check(role: kAXStaticTextRole, focused: false, broadRead: true, readsRange: false)
    }

    func testExactReadAndLegitimateSelectionKeepTheirRange() throws {
        try check(role: kAXStaticTextRole, focused: false, broadRead: false, readsRange: true)
        try check(role: kAXStaticTextRole, focused: true, broadRead: true, readsRange: true)
        try check(role: kAXTextFieldRole, focused: false, broadRead: true, readsRange: true)
    }

    private func check(role: String, focused: Bool, broadRead: Bool, readsRange: Bool) throws {
        let element = AXUIElementCreateApplication(getpid())
        let range = kAXSelectedTextRangeAttribute as String
        let fields = [kAXRoleAttribute, kAXFocusedAttribute, kAXValueAttribute, range]
        let value = "Label" as CFString
        var calls = [String]()
        let api = AXAttributeReader.API(batch: { _, names in
            calls += names
            let values: [Any] = names.map { name in
                switch name {
                case kAXRoleAttribute: role
                case kAXFocusedAttribute: focused
                default: value
                }
            }
            return (.success, values as CFArray)
        }, single: { _, name in
            calls.append(name)
            return (.success, value)
        })
        let read = try AXAttributeReader.read(
            element, fields: fields, api: api, deferStaticTextRange: broadRead, withinBudget: { true })
        XCTAssertEqual(calls.filter { $0 == range }.count, readsRange ? 1 : 0)
        XCTAssertEqual(read.batchFields.contains(range), !broadRead)
        XCTAssertEqual(read.fields.first { $0.name == kAXValueAttribute }?.value as? String, "Label")
        XCTAssertEqual(read.fields.contains { $0.name == range }, readsRange)
    }
}
