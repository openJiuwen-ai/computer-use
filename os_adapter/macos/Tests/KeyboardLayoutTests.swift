// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Carbon
import XCTest
@testable import ComputerUseDriver

final class KeyboardLayoutTests: XCTestCase {
    /// Look up the bundled mapping without selecting it or posting events.
    @MainActor private func chord(_ key: String, layout: String) throws -> Input.KeyChord {
        let filter = [kTISPropertyInputSourceID as String: "com.apple.keylayout." + layout] as CFDictionary
        let sources = TISCreateInputSourceList(filter, true).takeRetainedValue() as? [TISInputSource]
        let source = try XCTUnwrap(sources?.first)
        return try Input.chord(key, layout: { source })
    }

    @MainActor func testCommandDeleteUsesTheMacDeleteKeyAndPreservesForwardDelete() throws {
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        for (name, code) in [("Delete", kVK_Delete), ("BackSpace", kVK_Delete), ("ForwardDelete", kVK_ForwardDelete)] {
            let chord = try Input.chord("super+" + name, layout: { nil })
            let events = try Input.keyEvents(chord, source: source)
            let expected = [Int64(kVK_Command), Int64(code)]
            XCTAssertEqual(events.downs.map { $0.getIntegerValueField(.keyboardEventKeycode) }, expected, name)
            XCTAssertEqual(events.ups.map { $0.getIntegerValueField(.keyboardEventKeycode) }, expected, name)
            XCTAssertEqual(events.downs.last?.flags, .maskCommand, name)
        }
    }

    @MainActor func testMissingLayoutAfterEncodingKeepsOriginalShortcut() throws {
        for name in ["super+s", "super+v"] {
            let original = try chord(name, layout: "US")
            let events = try Input.keyEvents(original, source: XCTUnwrap(CGEventSource(stateID: .privateState)))
            var checks = 0
            for index in events.downs.indices {
                try original.validateDown(at: index, receiver: { checks += 1 }) {
                    try Input.sampleChord(name, layout: { nil })
                }
            }
            XCTAssertEqual(checks, 2)
            let codes = events.downs.map { $0.getIntegerValueField(.keyboardEventKeycode) }
            XCTAssertEqual(codes, [55, name == "super+s" ? 1 : 9])
            XCTAssertEqual(events.ups.map { $0.getIntegerValueField(.keyboardEventKeycode) }, codes)
        }
    }

    @MainActor func testUnusableOrConflictingLayoutDoesNotInventAnInitialKey() throws {
        XCTAssertThrowsError(try Input.chord("super+s", layout: { nil }))
        let original = try chord("a", layout: "US")
        XCTAssertThrowsError(try original.validateDown(at: 0, receiver: {}) {
            try chord("a", layout: "Russian")
        })
        XCTAssertThrowsError(try original.validateDown(at: 0, receiver: { throw CancellationError() }) {
            XCTFail("cancelled before comparing layouts")
            return nil
        }) { XCTAssertTrue($0 is CancellationError) }
    }

    @MainActor func testShortcutStillMatchesAfterTheLastReceiverQuery() throws {
        let original = try chord("super+a", layout: "US")
        let changed = try chord("super+a", layout: "French")
        for index in 0...1 {
            var current = original
            XCTAssertThrowsError(try original.validateDown(at: index, receiver: { current = changed }) { current }) {
                XCTAssertEqual(($0 as? DriverError)?.code, .inputUnavailable)
            }
            XCTAssertNoThrow(try original.validateDown(at: index, receiver: { current = original }) { current })
        }
        let named = try Input.chord("shift+Right")
        try named.validateDown(at: 1, receiver: {}) {
            XCTFail("a named key has no typing layout dependency")
            return named
        }
    }

    @MainActor func testFrenchSelectAllUsesTheKeyThatProducesA() throws {
        let binding = try chord("super+a", layout: "French")
        XCTAssertEqual(binding.code, 12)
        XCTAssertEqual(binding.modifiers, ["super"])
        XCTAssertNotNil(binding.keyboardType)
        XCTAssertEqual(try chord("super+z", layout: "German").code, 16)
    }

    @MainActor func testCommandLayoutCanDifferFromThePlainTypingLayout() throws {
        let layout = "DVORAK-QWERTYCMD"
        XCTAssertEqual(try chord("v", layout: layout).code, 47)
        XCTAssertEqual(try chord("super+v", layout: layout).code, 9)
        XCTAssertEqual(try chord("ctrl+v", layout: layout).code, 9)
        let shifted = try chord("super+shift+v", layout: layout)
        XCTAssertEqual(shifted.code, 9)
        XCTAssertEqual(shifted.modifiers, ["super", "shift"])
    }

    @MainActor func testBaseKeysKeepExplicitModifiersAndLiteralGlyphsKeepTheirShift() throws {
        let letter = try chord("ctrl+alt+shift+a", layout: "French")
        XCTAssertEqual(letter.code, 12)
        XCTAssertEqual(letter.modifiers, ["ctrl", "alt", "shift"])
        let frenchNumber = try chord("1", layout: "French")
        XCTAssertEqual(frenchNumber.code, 18)
        XCTAssertEqual(frenchNumber.modifiers, ["shift"])
        let shiftedNumber = try chord("shift+1", layout: "US")
        XCTAssertEqual(shiftedNumber.code, 18)
        XCTAssertEqual(shiftedNumber.modifiers, ["shift"])
        let questionMark = try chord("super+?", layout: "US")
        XCTAssertEqual(questionMark.code, 44)
        XCTAssertEqual(questionMark.modifiers, ["super", "shift"])
        let dvorakPlus = try chord("super+literal-plus", layout: "DVORAK-QWERTYCMD")
        XCTAssertEqual(dvorakPlus.code, 24)
        XCTAssertEqual(dvorakPlus.modifiers, ["super", "shift"])
    }

    @MainActor func testControlShiftUsesTheFrenchLetterAndPairedModifierFlags() throws {
        let binding = try chord("ctrl+shift+a", layout: "French")
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        let events = try Input.keyEvents(binding, source: source)
        XCTAssertEqual(events.downs.map { $0.getIntegerValueField(.keyboardEventKeycode) }, [59, 56, 12])
        XCTAssertEqual(events.downs.map(\.flags), [.maskControl, [.maskControl, .maskShift], [.maskControl, .maskShift]])
        XCTAssertEqual(events.ups.reversed().map(\.flags), [[.maskControl, .maskShift], .maskControl, []])
    }

    @MainActor func testUnencodablePrintableAndLayoutIndependentNamedKey() throws {
        XCTAssertThrowsError(try chord("a", layout: "Russian")) {
            XCTAssertEqual(($0 as? DriverError)?.code, .inputUnavailable)
        }
        XCTAssertEqual(try chord("super+a", layout: "Russian").code, 0)
        XCTAssertEqual(try chord("ctrl+a", layout: "Russian").code, 0)
        let navigation = try Input.chord("shift+Right", layout: {
            XCTFail("a named direction key should not query the typing layout")
            return nil
        })
        XCTAssertEqual(navigation.code, 124)
        XCTAssertNil(navigation.keyboardType)
    }
}
