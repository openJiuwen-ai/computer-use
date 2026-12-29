// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeLiteralSelectionTests: XCTestCase {
    private typealias Request = NativeLiteralSelection.Request
    private typealias Field = AXRead<CFTypeRef>

    private func range(_ start: Int, _ length: Int) -> AXValue {
        var value = CFRange(location: start, length: length)
        return AXValueCreate(.cfRange, &value)!
    }

    func testLiteralSelectionUsesUTF16AndIncludesExactWhitespace() throws {
        let request = try Request(["expectedValue": "🎹e\u{301}\t  文\nA", "text": "  文\n"])
        XCTAssertEqual(request.range, NSRange(location: 5, length: 4))
        let spaces = try Request(["expectedValue": "甲  乙", "text": "  "])
        XCTAssertEqual(spaces.range, NSRange(location: 1, length: 2))
    }

    func testNoGuessingDuplicateMissingOrComposedValues() throws {
        for (value, needle) in [("aaa", "aa"), ("12:30 12:30", "12:30"), ("🎹", ""), ("e\u{301}", "é")] {
            XCTAssertThrowsError(try Request(["expectedValue": value, "text": needle]))
        }
        let request = try Request(["expectedValue": "éa", "text": "a"])
        XCTAssertFalse(request.matches { $0 == kAXValueAttribute ? .value("e\u{301}a" as CFString) : .unsupported })
        XCTAssertFalse(request.matches { $0 == kAXValueAttribute ? .value("ña" as CFString) : .unsupported })
    }

    func testRequiresExactLiveRangeAndUnchangedValue() throws {
        let value = "交接  12:30  服务台"
        let request = try Request(["expectedValue": value, "text": "12:30"])
        var fields: [String: Field] = [
            kAXValueAttribute: .value(value as CFString),
            kAXNumberOfCharactersAttribute: .value(NSNumber(value: value.utf16.count)),
            kAXSelectedTextRangeAttribute: .value(range(3, 5))
        ]
        XCTAssertTrue(request.matches { fields[$0] ?? .unsupported })
        XCTAssertFalse(request.confirmed { fields[$0] ?? .unsupported })
        fields[kAXSelectedTextRangeAttribute] = .value(range(4, 5))
        XCTAssertTrue(request.confirmed { fields[$0] ?? .unsupported })
        fields[kAXSelectedTextRangesAttribute] = .value([range(4, 5), range(0, 1)] as CFArray)
        XCTAssertFalse(request.confirmed { fields[$0] ?? .unsupported })
        fields[kAXSelectedTextRangesAttribute] = .unsupported
        fields[kAXNumberOfCharactersAttribute] = .value(NSNumber(value: 999))
        XCTAssertFalse(request.confirmed { fields[$0] ?? .unsupported })
        fields[kAXNumberOfCharactersAttribute] = .unsupported
        fields["AXTextInputMarkedRange"] = .value(range(4, 1))
        XCTAssertFalse(request.matches { fields[$0] ?? .unsupported })
    }
}
