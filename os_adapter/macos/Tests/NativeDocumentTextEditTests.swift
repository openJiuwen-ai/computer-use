// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeDocumentTextEditTests: XCTestCase {
    private typealias Edit = NativeDocumentTextEdit
    private typealias Field = AXRead<CFTypeRef>

    private func range(_ offset: Int, _ length: Int) -> AXValue {
        var value = CFRange(location: offset, length: length)
        return AXValueCreate(.cfRange, &value)!
    }

    private func document(_ changed: [String: Field] = [:], replace: Bool = false, deny: String? = nil)
        -> NativeTextSelection?
    {
        let selection = range(1, 5)
        let plain: [String: Field] = [
            kAXRoleAttribute: .value(kAXTextAreaRole as CFString),
            kAXNumberOfCharactersAttribute: .value(NSNumber(value: "a甲é😀b".utf16.count)),
            kAXSelectedTextRangeAttribute: .value(selection),
            kAXSelectedTextRangesAttribute: .value([selection] as CFArray),
            kAXSharedCharacterRangeAttribute: .value(range(0, 7)), "AXTextInputMarkedRange": .value(range(7, 0))
        ]
        return Edit.editableSelection(
            replace: replace,
            field: { key in
                XCTAssertNotEqual(key, kAXValueAttribute)
                return changed[key] ?? plain[key] ?? .unsupported
            }, writable: { .value($0 != deny) })
    }

    func testOnlyTheAddressedDocumentHasIndependentEditingEvidence() throws {
        XCTAssertTrue(Edit.plainDocument("file:///tmp/note%20one.txt"))
        XCTAssertFalse(Edit.plainDocument("file:///tmp/note.rtf"))
        XCTAssertFalse(Edit.plainDocument("https://example.invalid/document.txt"))
        XCTAssertFalse(Edit.plainDocument(nil))
        let window = AXUIElementCreateApplication(201)
        let editor = AXUIElementCreateApplication(202)
        let other = AXUIElementCreateApplication(203)
        let proof = Edit.Contract(pid: 204, window: window, editor: editor, replace: true)
        XCTAssertNotEqual(proof, Edit.Contract(pid: 204, window: window, editor: other, replace: true))
        XCTAssertNotEqual(proof, Edit.Contract(pid: 204, window: other, editor: editor, replace: true))
        XCTAssertNotEqual(proof, Edit.Contract(pid: 204, window: window, editor: editor, replace: false))
        let declaration = NativeInputUnit.documentText(proof).declaration(
            id: "edit", supported: true, readiness: .init())
        XCTAssertEqual(declaration["unit"] as? String, "native_text_edit")
        XCTAssertEqual(declaration["channel"] as? String, "object")
        XCTAssertEqual(declaration["globalInput"] as? String, "no")
        let impact = try XCTUnwrap(declaration["preparationImpact"] as? [String: String])
        XCTAssertEqual(impact, ["activation": "no", "clipboard": "no", "keyboard": "no", "mouse": "no"])
    }

    func testNativeRangeEligibilityIsIndependentOfTheKeyWindowOrAXValue() {
        let selection = NativeTextSelection(count: 7, location: 1, length: 5)
        XCTAssertEqual(document(), selection)
        XCTAssertEqual(document(replace: true), selection)
        XCTAssertEqual(document(deny: kAXSelectedTextRangeAttribute), selection)
        XCTAssertNil(document(replace: true, deny: kAXSelectedTextRangeAttribute))
        XCTAssertNil(document(deny: kAXSelectedTextAttribute))
        XCTAssertNil(document(["AXReadOnly": .value(kCFBooleanTrue)]))
        XCTAssertNil(document(["AXEditable": .value(kCFBooleanFalse)]))
        XCTAssertNil(document([kAXEnabledAttribute: .value(kCFBooleanFalse)]))
        XCTAssertNil(document([kAXSubroleAttribute: .value(kAXSecureTextFieldSubrole as CFString)]))
        XCTAssertNil(document([kAXRoleAttribute: .value(kAXTextFieldRole as CFString)]))
        XCTAssertNil(document(["AXTextInputMarkedRange": .value(range(1, 3))]))
        XCTAssertNil(document([kAXSharedCharacterRangeAttribute: .value(range(0, 5))], replace: true))
        XCTAssertNil(document([kAXNumberOfCharactersAttribute: .unsupported]))
        XCTAssertNil(document([kAXSelectedTextRangesAttribute: .value([range(0, 3), range(6, 1)] as CFArray)]))
        XCTAssertNil(document([kAXSelectedTextRangeAttribute: .value(range(6, 8))]))
    }

    func testOnlyARequiredSelectionChangeNeedsARangeSetter() {
        let all = range(0, 7)
        let known = document(
            [kAXSelectedTextRangeAttribute: .value(all), kAXSelectedTextRangesAttribute: .value([all] as CFArray)],
            replace: true, deny: kAXSelectedTextRangeAttribute)
        XCTAssertEqual(known?.full, true)
        XCTAssertNotNil(document([kAXSharedCharacterRangeAttribute: .value(range(0, 6))], replace: false))
        XCTAssertNil(document([kAXSharedCharacterRangeAttribute: .value(range(0, 6))], replace: true))
    }

    func testInsertionMakesOneWriteAndReplacementSelectsOnceOnlyWhenNeeded() throws {
        let part = try XCTUnwrap(document())
        let full = NativeTextSelection(count: 7, location: 0, length: 7)
        let empty = NativeTextSelection(count: 0, location: 0, length: 0)
        func run(_ before: NativeTextSelection, _ replace: Bool, _ text: String) throws -> [String] {
            var events: [String] = []
            let satisfied = try Edit.deliver(
                before: before, replace: replace, text: text, selectAll: { events.append("selection") },
                write: { selected in
                    XCTAssertEqual(selected, !events.isEmpty)
                    events.append("content")
                })
            XCTAssertEqual(satisfied, events.isEmpty)
            return events
        }
        XCTAssertEqual(try run(part, false, "甲é😀乙"), ["content"])
        XCTAssertEqual(try run(part, true, "Parcel"), ["selection", "content"])
        XCTAssertEqual(try run(full, true, "Parcel"), ["content"])
        XCTAssertEqual(try run(part, true, ""), ["selection", "content"])
        XCTAssertEqual(try run(empty, true, ""), [])
        XCTAssertEqual(try run(empty, true, "X"), ["content"])
    }

    func testFailedSelectionAndChangedExtentDoNotSendOrReplayContent() throws {
        let initial = try XCTUnwrap(document())
        var selections = 0
        XCTAssertThrowsError(
            try Edit.deliver(
                before: initial, replace: true, text: "Parcel",
                selectAll: {
                    selections += 1
                    throw CancellationError()
                }, write: { _ in XCTFail("no content after interruption") }))
        XCTAssertEqual(selections, 1)
        XCTAssertThrowsError(try Edit.requireSelection(initial, replace: true, selected: true)) { error in
            XCTAssertEqual((error as? DriverError)?.effect, .possible)
        }
        XCTAssertThrowsError(try Edit.requireSelection(nil, replace: false, selected: false)) { error in
            XCTAssertTrue(error is NativeRouteUnavailable)
        }
        XCTAssertNoThrow(try Edit.requireSelection(initial, replace: false, selected: false))
    }
}
