// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeChromiumDragFocusTests: XCTestCase {
    func testFocusedDocumentOwnsItsContentButAnotherHostViewStillMatters() {
        typealias Focus = NativeChromiumDocumentFocus
        func locate(_ sibling: Focus.SearchNode?, documentOwnsFocus: Bool) -> Int? {
            // The host exposes a separate view and a 100-paragraph document.
            // The document is visited first, then its host sibling.
            Focus.findDocument(in: 0, withinBudget: { true }, classify: { node in
                node == 1 ? .document(ownsContentFocus: documentOwnsFocus) : sibling
            }, children: { node, _ in
                if node == 0 { return [2, 1] }
                return node == 1 ? Array(3...102) : []
            })
        }
        XCTAssertEqual(locate(.container, documentOwnsFocus: true), 1)
        XCTAssertNil(locate(nil, documentOwnsFocus: true))
        XCTAssertNil(locate(.document(ownsContentFocus: true), documentOwnsFocus: true))
        XCTAssertNil(locate(.container, documentOwnsFocus: false))
    }

    private func range(_ location: CFIndex, _ length: CFIndex) throws -> AXRead<CFTypeRef> {
        var range = CFRange(location: location, length: length)
        return try .value(XCTUnwrap(AXValueCreate(.cfRange, &range)))
    }

    func testCollapsedRangeIsEvidenceEvenWhenOtherSelectionAttributesAreUnreported() throws {
        XCTAssertNotNil(NativeChromiumDocumentFocus.selection(
            text: .unavailable(.noValue), range: try range(0, 0), markers: .unsupported))
        XCTAssertNotNil(NativeChromiumDocumentFocus.selection(
            text: .value("" as CFString), range: try range(8, 0), markers: .unavailable(.noValue)))
        XCTAssertNil(NativeChromiumDocumentFocus.selection(
            text: .value("" as CFString), range: .unavailable(.noValue), markers: .unsupported))
    }

    func testConflictingOrUnreadableSelectionSkipsOptionalFocusPreparation() throws {
        XCTAssertNil(NativeChromiumDocumentFocus.selection(
            text: .value("selected" as CFString), range: try range(0, 0), markers: .unsupported))
        XCTAssertNil(NativeChromiumDocumentFocus.selection(
            text: .unavailable(.noValue), range: try range(3, 4), markers: .unsupported))
        XCTAssertNil(NativeChromiumDocumentFocus.selection(
            text: .value("" as CFString), range: try range(0, 0), markers: .unavailable(.cannotComplete)))
    }

    func testRecheckingSelectionDistinguishesTheSameCaretFromMovedCaret() throws {
        func selection(_ location: CFIndex) throws -> NativeChromiumDocumentFocus.Selection {
            try XCTUnwrap(NativeChromiumDocumentFocus.selection(
                text: .value("" as CFString), range: range(location, 0), markers: .unsupported))
        }
        let before = try selection(4)
        XCTAssertTrue(before.matches(try selection(4)))
        XCTAssertFalse(before.matches(try selection(0)))
    }
}
