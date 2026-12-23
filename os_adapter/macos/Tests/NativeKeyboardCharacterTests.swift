// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeKeyboardCharacterTests: XCTestCase {
    func testIdentifiedForegroundFieldCanTakeOneCharacterWithoutChangingItsClientRequirement() throws {
        let owner: pid_t = 901
        let mapping = WindowGeometry.WindowMapping(id: 17, pid: owner, frame: .zero, title: nil, width: 10, height: 10)
        var query = NativeKeyboardRecipient.Queries()
        query.focusReport = { _ in .absent }
        var recipient = try NativeKeyboardRecipient.resolve(mapping, using: query)
        func unexpected(_ field: AXUIElement, _ area: AXUIElement) -> Bool {
            XCTFail("This client must not inspect a renderer field")
            return true
        }
        XCTAssertTrue(recipient.permitsComposedCharacters("👩🏼‍💻", owner: owner, plainRendererField: unexpected))
        recipient.requiresForegroundTextClient = true
        XCTAssertFalse(recipient.permitsComposedCharacters("👩🏼‍💻", owner: owner, plainRendererField: unexpected))
        let field = AXUIElementCreateApplication(902), area = AXUIElementCreateApplication(903)
        recipient.expectedLocalFocus = .init(element: field, window: AXUIElementCreateApplication(904))
        XCTAssertFalse(recipient.permitsComposedCharacters("👩🏼‍💻", owner: owner, plainRendererField: unexpected))
        recipient.expectedLocalFocus?.webArea = area
        XCTAssertFalse(recipient.permitsComposedCharacters("👩🏼‍💻", owner: 905, plainRendererField: unexpected))
        XCTAssertFalse(recipient.permitsComposedCharacters("👩🏼‍💻", owner: owner) { _, _ in false })
        XCTAssertTrue(recipient.permitsComposedCharacters("👩🏼‍💻", owner: owner) { editor, web in
            CFEqual(editor, field) && CFEqual(web, area)
        })
        for simple in ["LakeP", "湖🙂", "\r\n", "x" + String(repeating: "\u{301}", count: 20)] {
            XCTAssertFalse(recipient.permitsComposedCharacters(simple, owner: owner, plainRendererField: unexpected))
        }
        var queries = 0
        XCTAssertTrue(recipient.permitsComposedCharacters("LakeP葛\u{e0100}👩🏼‍💻", owner: owner) { _, _ in
            queries += 1
            return true
        })
        XCTAssertEqual(queries, 1)
        XCTAssertTrue(recipient.requiresForegroundTextClient)
    }

    func testOneInputOpportunityForEachComposedCharacterBeforeAdvancingFocus() async throws {
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        for character in ["e\u{301}", "👩🏼‍💻", "🇨🇳", "1️⃣", "葛\u{e0100}"] {
            for prefix in ["", "x"] {
                var fields = ["", "LOCK-7"], events = 0
                func receive(_ value: String, _ delay: TimeInterval?) {
                    XCTAssertEqual(delay == nil, events == 0)
                    let target = events <= prefix.count ? 0 : 1
                    if events == prefix.count + 1 { fields[1] = "" }
                    fields[target] += value
                    events += 1
                }
                try await Input.sendTextPairs(prefix + character, sendComposed: { text, delay in
                    let events = try XCTUnwrap(Input.atomicTextEvents(text, source: source))
                    XCTAssertEqual(Array(self.read(events.up).utf16), Array(text.utf16))
                    receive(self.read(events.down), delay)
                    return true
                }) { scalar, delay in receive(String(scalar), delay) }
                XCTAssertEqual(fields.map { Array($0.utf16) }, [prefix + character, "LOCK-7"].map { Array($0.utf16) })
                XCTAssertEqual(events, prefix.count + 1)
            }
        }
    }

    func testIndependentKeysVetoAndFallbackStayAtTheirOriginalPositions() async throws {
        var attempted = [String](), accepted = [String]()
        let long = "z" + String(repeating: "\u{301}", count: 20)
        let input = "A👩🏼‍💻a🇨🇳中\r\n" + long
        try await Input.sendTextPairs(input, sendComposed: { text, _ in
            attempted.append(text)
            guard text != "🇨🇳" else { return false }
            accepted.append(text)
            return true
        }) { scalar, _ in
            if scalar != "a" { accepted.append(String(scalar)) }
        }
        XCTAssertEqual(attempted, ["👩🏼‍💻", "🇨🇳"])
        XCTAssertEqual(accepted, ["A", "👩🏼‍💻", "🇨", "🇳", "中", "\r", "\n"] + long.unicodeScalars.map(String.init))
        var original = ""
        try await Input.sendTextPairs(input) { scalar, _ in original.unicodeScalars.append(scalar) }
        XCTAssertEqual(Array(original.utf16), Array(input.utf16))
    }

    func testUncertainDispatchDoesNotReplayTheCharacterOrSendItsSuffix() async throws {
        var posted = [String]()
        do {
            try await Input.sendTextPairs("a👩🏼‍💻b", sendComposed: { text, _ in
                posted.append(text)
                throw CancellationError()
            }) { scalar, _ in posted.append(String(scalar)) }
            XCTFail("uncertain down must stop further input")
        } catch is CancellationError {}
        XCTAssertEqual(posted, ["a", "👩🏼‍💻"])
    }

    func testDirectedUnicodeRetainsItsLiteralAtReleaseAfterAnEditorAdvances() throws {
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        for text in ["湖", "é", "한", "ع"] {
            let pair = try XCTUnwrap(Input.atomicTextEvents(text, source: source))
            for event in [pair.down, pair.up] {
                let data = try XCTUnwrap(event.data)
                let wire = try XCTUnwrap(CGEvent(withDataAllocator: nil, data: data))
                // Quartz alone reports the expected value even if AppKit
                // later translates an unmatched release as the letter A.
                let view = try XCTUnwrap(NSEvent(cgEvent: wire))
                XCTAssertEqual(Array(try XCTUnwrap(view.characters).utf16), Array(text.utf16))
            }
            XCTAssertEqual(pair.up.type, .keyUp)
            XCTAssertEqual(pair.up.flags, pair.down.flags)
            for field: CGEventField in [
                .keyboardEventKeycode, .keyboardEventKeyboardType, .keyboardEventAutorepeat,
                .eventSourceStateID, .eventSourceUserData
            ] {
                XCTAssertEqual(pair.up.getIntegerValueField(field), pair.down.getIntegerValueField(field))
            }
        }
    }

    func testPhysicalKeysGlobalReleasesAndMultiUnitTextKeepTheirTranslation() throws {
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        for (text, global) in [("A", false), ("A", true), ("湖", true), ("Ax", false), ("👩🏼‍💻", false)] {
            let mapped = text == "A"
            let pair = try XCTUnwrap(Input.atomicTextEvents(
                text, source: source, key: mapped ? (0, .maskShift) : nil, foreground: global))
            let physical = try XCTUnwrap(CGEvent(keyboardEventSource: source, virtualKey: 0, keyDown: false))
            physical.flags = mapped && !global ? .maskShift : []
            let literal = Array(text.utf16)
            physical.keyboardSetUnicodeString(stringLength: literal.count, unicodeString: literal)
            XCTAssertEqual(NSEvent(cgEvent: pair.up)?.characters, NSEvent(cgEvent: physical)?.characters)
            XCTAssertEqual(pair.up.flags, physical.flags)
            XCTAssertEqual(pair.down.flags, mapped ? .maskShift : [])
        }
    }

    private func read(_ event: CGEvent) -> String {
        var count = 0
        var buffer = [UniChar](repeating: 0, count: 40)
        event.keyboardGetUnicodeString(maxStringLength: buffer.count, actualStringLength: &count, unicodeString: &buffer)
        return String(decoding: buffer.prefix(count), as: UTF16.self)
    }
}
