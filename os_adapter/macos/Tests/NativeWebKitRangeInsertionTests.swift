// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeWebKitRangeInsertionTests: XCTestCase {
    func testAdvertisedRangeEditingDoesNotDependOnAnInstalledBuildNumber() {
        XCTAssertTrue(NativeWebKitRangeInsertion.advertisesRangeEdit(["AXReplaceRangeWithText"]))
        XCTAssertFalse(NativeWebKitRangeInsertion.advertisesRangeEdit(["AXBoundsForRange"]))
        XCTAssertFalse(NativeWebKitRangeInsertion.advertisesRangeEdit(nil))
    }

    func testReadsTheExactContiguousUTF16SelectionAndRequiresRealBounds() throws {
        let value = "甲🙂ab END"
        func current(_ location: Int, _ length: Int, selectedText: String? = "", plural: Bool = false,
                     hasRange: Bool = true) throws -> NativeWebKitRangeInsertion.Selection? {
            var range = CFRange(location: location, length: length)
            var other = CFRange(location: 0, length: 1)
            let primary = try XCTUnwrap(AXValueCreate(.cfRange, &range))
            let second = try XCTUnwrap(AXValueCreate(.cfRange, &other))
            return NativeWebKitRangeInsertion.Selection.read { name in
                switch name {
                case kAXValueAttribute: return .value(value as CFString)
                case kAXSelectedTextAttribute: return selectedText.map { .value($0 as CFString) } ?? .unsupported
                case kAXNumberOfCharactersAttribute: return .value(NSNumber(value: value.utf16.count))
                case kAXSelectedTextRangeAttribute: return hasRange ? .value(primary) : .unsupported
                case kAXSelectedTextRangesAttribute: return plural ? .value([primary, second] as CFArray) : .unsupported
                default: return .unsupported
                }
            }
        }
        XCTAssertEqual(try current(1, 3, selectedText: "🙂a")?.range, NSRange(location: 1, length: 3))
        XCTAssertEqual(try current(4, 0)?.range, NSRange(location: 4, length: 0))
        XCTAssertNil(try current(2, 0)) // Splits the UTF-16 surrogate pair.
        XCTAssertNil(try current(0, 200))
        XCTAssertNil(try current(1, 3, selectedText: "🙂a", plural: true))
        XCTAssertNil(try current(1, 3, selectedText: "🙂a", hasRange: false))
        XCTAssertNil(try current(1, 3, selectedText: "ab"))
        XCTAssertNil(try current(4, 0, selectedText: nil))
    }

    func testOnlyPassiveLayoutChildrenMirroringTheEntireFieldValueRepresentPlainText() {
        typealias Range = NativeWebKitRangeInsertion
        XCTAssertTrue(Range.isPassiveTextControlGroup(role: "AXGroup", value: .value("" as CFString), actions: ["AXShowMenu"]))
        XCTAssertFalse(Range.isPassiveTextControlGroup(
            role: "AXStaticText", value: .value("ARIA textbox contents" as CFString), actions: []))
        XCTAssertFalse(Range.isPassiveTextControlGroup(
            role: "AXGroup", value: .value("" as CFString), actions: ["AXPress"]))
        XCTAssertFalse(Range.isPassiveTextControlGroup(role: "AXGroup", value: .value(NSNumber(value: 42)), actions: []))
        XCTAssertFalse(Range.isPassiveTextControlGroup(role: "AXGroup", value: .unavailable(.cannotComplete), actions: []))
        XCTAssertTrue(Range.mirrorsPlainText(role: "AXStaticText", value: "甲🙂ab", fieldValue: "甲🙂ab"))
        XCTAssertFalse(Range.mirrorsPlainText(role: "AXStaticText", value: "ab", fieldValue: "甲🙂ab"))
    }

    func testWholeReplacementUsesTheEditableLiteralAndNeverTheCaretExtent() {
        let value = "甲🙂body"
        let count = value.utf16.count
        XCTAssertEqual(NativeWebKitRangeInsertion.Selection.whole(
            value: value, characterCount: count, markerText: value)?.range,
            NSRange(location: 0, length: count))
        XCTAssertNil(NativeWebKitRangeInsertion.Selection.whole(
            value: value, characterCount: 0, markerText: ""))
        XCTAssertNil(NativeWebKitRangeInsertion.Selection.whole(
            value: value, characterCount: count, markerText: "generated " + value))
        XCTAssertNil(NativeWebKitRangeInsertion.Selection.whole(
            value: value, characterCount: value.count, markerText: value))
    }

    func testWholeBodyBoundsSpanAllDirectTextLeaves() {
        typealias Range = NativeWebKitRangeInsertion
        XCTAssertTrue(Range.coversWholeBody(leaves: [1, 2], startOwner: 1, endOwner: 2))
        XCTAssertTrue(Range.coversWholeBody(leaves: [1], startOwner: 1, endOwner: 1))
        XCTAssertFalse(Range.coversWholeBody(leaves: [1, 2], startOwner: 1, endOwner: 1))
        XCTAssertFalse(Range.coversWholeBody(leaves: [1, 2], startOwner: 2, endOwner: 1))
        XCTAssertFalse(Range.coversWholeBody(leaves: [1, 2], startOwner: 1, endOwner: 3))
        XCTAssertFalse(Range.coversWholeBody(leaves: [1, 1], startOwner: 1, endOwner: 1))
        XCTAssertFalse(Range.coversWholeBody(leaves: [], startOwner: 1, endOwner: 1))
    }

    func testKeyboardSelectionAllowsOnlyMarkerEndpointsThatBelongToTheOriginalEditor() {
        let parent = [19: 18, 18: 16, 16: 12, 12: 10, 42: 41]
        func owns(_ endpoint: Int, editor: Int) -> Bool {
            NativeWebKitRangeInsertion.editorOwnsMarker(endpoint, editor: editor) { parent[$0] }
        }
        XCTAssertTrue(owns(19, editor: 10))
        XCTAssertTrue(owns(10, editor: 10))
        XCTAssertFalse(owns(42, editor: 10))
        XCTAssertFalse(owns(19, editor: 41))
    }

    func testKeyboardPreparationMustSelectTheCompleteUnchangedLiteral() throws {
        typealias Range = NativeWebKitRangeInsertion
        let original = "甲🙂BODY:"
        let count = original.utf16.count
        let expected = try XCTUnwrap(Range.Selection.whole(value: original, characterCount: count, markerText: original))
        func isCurrent(value: String, length: Int, selected: String) throws -> Bool {
            var range = CFRange(location: 0, length: length)
            let nativeRange = try XCTUnwrap(AXValueCreate(.cfRange, &range))
            return expected.isCurrent { attribute in
                switch attribute {
                case kAXValueAttribute: .value(value as CFString)
                case kAXSelectedTextAttribute: .value(selected as CFString)
                case kAXNumberOfCharactersAttribute: .value(NSNumber(value: value.utf16.count))
                case kAXSelectedTextRangeAttribute: .value(nativeRange)
                default: .unsupported
                }
            }
        }
        XCTAssertTrue(try isCurrent(value: original, length: count, selected: original))
        XCTAssertFalse(try isCurrent(value: original, length: 0, selected: ""))
        XCTAssertFalse(try isCurrent(value: original, length: count, selected: "BODY:"))
        let changed = "乙🙂BODY:"
        XCTAssertFalse(try isCurrent(value: changed, length: count, selected: changed))
    }

    @MainActor func testAcknowledgedRangeEditVerifiesOnlyTheObservedChangedValue() throws {
        let before = "甲🙂ab END", text = "地图🙂"
        let selection = NativeWebKitRangeInsertion.Selection(value: before, range: NSRange(location: 1, length: 3))
        for (observed, verified) in [("甲地图🙂b END", true), (before, false)] {
            var order = [String]()
            let result = try NativeWebKitRangeInsertion.deliver(
                selection, text: text, onDispatch: { order.append("barrier") }, onPosted: { order.append("posted") },
                invoke: { parameters in
                    order.append("invoke")
                    let decoded = parameters as NSDictionary
                    XCTAssertEqual(decoded["AXReplacementText"] as? String, text)
                    let raw = decoded["AXReplacementRange"].map { $0 as CFTypeRef }
                    if let raw, CFGetTypeID(raw) == AXValueGetTypeID() {
                        var range = CFRange()
                        XCTAssertTrue(AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cfRange, &range))
                        XCTAssertEqual(range.location, 1)
                        XCTAssertEqual(range.length, 3)
                    } else { XCTFail("Missing native UTF-16 range") }
                    return (.success, kCFBooleanTrue)
                }, observe: { order.append("observe"); return observed })
            XCTAssertEqual(result.verified, verified)
            XCTAssertEqual(order, ["barrier", "invoke", "posted", "observe"])
        }
    }

    @MainActor func testAcknowledgedSameValueRemainsUnconfirmed() throws {
        let selection = NativeWebKitRangeInsertion.Selection(value: "same", range: NSRange(location: 0, length: 4))
        let result = try NativeWebKitRangeInsertion.deliver(
            selection, text: "same", onDispatch: {}, onPosted: {}, invoke: { _ in (.success, kCFBooleanTrue) },
            observe: { XCTFail("A same-value read cannot confirm dispatch effects"); return "same" })
        XCTAssertFalse(result.verified)
    }

    @MainActor func testUnknownAndFalseRepliesAreNeverSafeToReplay() throws {
        let selection = NativeWebKitRangeInsertion.Selection(value: "old", range: NSRange(location: 1, length: 0))
        let replies: [(AXError, CFTypeRef?)] = [
            (.cannotComplete, nil), (.success, nil), (.success, NSNumber(value: 1)), (.success, kCFBooleanFalse),
        ]
        for reply in replies {
            var invocations = 0
            XCTAssertThrowsError(try NativeWebKitRangeInsertion.deliver(
                selection, text: "new", onDispatch: {}, onPosted: { XCTFail("Unconfirmed result was counted") },
                invoke: { _ in invocations += 1; return reply }, observe: { XCTFail("Unexpected observation"); return nil }
            )) { error in
                XCTAssertEqual((error as? DriverError)?.code, .executionUnknown)
                XCTAssertEqual((error as? DriverError)?.effect, .possible)
            }
            XCTAssertEqual(invocations, 1)
        }
    }
}
