// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Carbon
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeTextFragmentTests: XCTestCase {
    func testOnlyTheOriginalAutocompleteEditorCanGroupLayoutKeysIntoOneLiteralInput() throws {
        let window = AXUIElementCreateApplication(101), area = AXUIElementCreateApplication(102)
        let editor = AXUIElementCreateApplication(103), sibling = AXUIElementCreateApplication(104)
        let source = try XCTUnwrap(TISCopyCurrentASCIICapableKeyboardLayoutInputSource()?.takeRetainedValue())
        let layout = try XCTUnwrap(Input.LayoutText.Source.read(source))
        var receiver = NativeKeyboardRecipient(
            pid: 101, window: 9, remoteElement: nil, presenter: 101, process: nil, axWindow: 9,
            remoteRoute: nil, endpoint: nil, endpointProcess: nil)
        receiver.expectedLocalFocus = .init(element: editor, window: window, webArea: area)
        receiver.layoutText = try XCTUnwrap(Input.LayoutText.plan("Leaf-10-la.k", source: layout))
        @MainActor final class Host {
            var available = true
            var original = true
        }
        let hostState = Host()
        receiver.editingHostReady = { hostState.original }
        func pair(_ value: String, same: Bool = true, host: Bool = true) throws -> NativeCompletionText? {
            try NativeCompletionText.prepare(
                value, editor: same ? editor : sibling, delivery: .process(receiver),
                host: { host && CFEqual($0, editor) && CFEqual($1, area) && $2 == 101 },
                ready: { hostState.available && CFEqual($0, editor) && CFEqual($1, window) && $2 == 101 })
        }
        for token in ["", ".", "a\tb", "abc\ndef", "文字", String(repeating: "a", count: 4_097)] {
            XCTAssertNil(try pair(token))
        }
        // A commit character can accept a suggestion on either side of
        // the boundary used for unrelated, segmented text controls.
        for literal in ["Leaf-10-la.k234567890", String(repeating: "X", count: 10) + "Leaf-10-la.k",
                        String(repeating: "Ab9.", count: 1_024)] {
            let prepared = try XCTUnwrap(pair(literal))
            XCTAssertEqual(text(prepared.events.down), Array(literal.utf16))
            XCTAssertEqual(text(prepared.events.up), Array(literal.utf16))
        }
        XCTAssertNil(try pair("name.", same: false))
        XCTAssertNil(try pair("name.", host: false))
        let literal = "Leaf-10-la.k"
        let offer = try XCTUnwrap(pair(literal))
        XCTAssertEqual(text(offer.events.down), Array(literal.utf16))
        XCTAssertEqual(text(offer.events.up), Array(literal.utf16))
        XCTAssertNil(offer.delivery.processRecipient?.layoutText)
        XCTAssertNotNil(receiver.layoutText)
        let ready = try XCTUnwrap(offer.delivery.processRecipient?.editingHostReady)
        XCTAssertTrue(try ready())
        hostState.original = false
        XCTAssertFalse(try ready())
        hostState.original = true
        hostState.available = false
        XCTAssertThrowsError(try ready()) { XCTAssertTrue($0 is NativeCompletionText.Unavailable) }
        XCTAssertNil(try pair(literal))
        hostState.available = true
        receiver.requiresForegroundTextClient = true
        XCTAssertNil(try pair(literal))
        receiver.requiresForegroundTextClient = false
        XCTAssertNil(try NativeCompletionText.prepare(
            literal, editor: editor, delivery: .process(receiver), host: { _, _, _ in true },
            ready: { _, _, _ in true }, encode: { _ in nil }))
    }

    private func text(_ event: CGEvent) -> [UniChar] {
        var count = 0
        event.keyboardGetUnicodeString(maxStringLength: 0, actualStringLength: &count, unicodeString: nil)
        var data = [UniChar](repeating: 0, count: count)
        event.keyboardGetUnicodeString(maxStringLength: data.count, actualStringLength: &count, unicodeString: &data)
        return Array(data.prefix(count))
    }

    func testAFieldThatAdvancesAtItsLastCharacterReceivesThatWholeCharacter() throws {
        for (count, suffix) in [(19, "e\u{301}"), (18, "👩🏼‍💻"), (18, "🇨🇳"), (19, "葛\u{e0100}")] {
            let prefix = String(repeating: "x", count: count)
            let input = prefix + suffix
            let fragments = try XCTUnwrap(Input.prepareTextFragments(input, foreground: false))
            XCTAssertEqual(fragments.count, 2)
            var accepted = ""
            for fragment in fragments {
                let units = text(fragment.down)
                XCTAssertEqual(text(fragment.up), units)
                XCTAssertTrue((1...20).contains(units.count))
                if accepted.count < input.count {
                    accepted += String(decoding: units, as: UTF16.self)
                }
            }
            XCTAssertEqual(Array(accepted.utf16), Array(input.utf16))
        }
    }

    func testOrdinaryRunsStayPackedAndAnOversizeClusterStillKeepsEveryScalar() throws {
        let ascii = String(repeating: "a", count: 41)
        let long = "🙂" + String(repeating: "\u{301}", count: 24)
        for input in [ascii, long, "中" + long + "尾", String(repeating: "🇨🇳", count: 11), ""] {
            let fragments = try XCTUnwrap(Input.prepareTextFragments(input, foreground: false))
            let encoded = fragments.map { text($0.down) }
            XCTAssertTrue(encoded.allSatisfy { (1...20).contains($0.count) })
            XCTAssertEqual(encoded.flatMap { $0 }, Array(input.utf16))
            XCTAssertEqual(encoded, fragments.map { text($0.up) })
            if input == ascii { XCTAssertEqual(encoded.map(\.count), [20, 20, 1]) }
            for part in encoded {
                XCTAssertEqual(Array(String(decoding: part, as: UTF16.self).utf16), part)
            }
        }
    }
}
