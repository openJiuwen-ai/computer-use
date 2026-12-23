// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeWebKitRangeInsertionTests: XCTestCase {
    func testEmptyInsertionRequiresTheOriginalReceiverAtPlanningAndDispatch() {
        typealias Selection = NativeWebKitRangeInsertion.Selection
        let empty = Selection(value: "", range: NSRange(location: 0, length: 0))
        var focused = "Reference"
        func addressesDestination() -> Bool {
            empty.addressesInsertion(value: "") { focused == "Destination" }
        }
        XCTAssertFalse(addressesDestination())
        focused = "Destination"
        XCTAssertTrue(addressesDestination())
        focused = "Reference"
        XCTAssertFalse(addressesDestination())

        let selected = Selection(value: "Seed", range: NSRange(location: 1, length: 2))
        XCTAssertTrue(selected.addressesInsertion(value: "Seed") {
            XCTFail("A nonempty control has its own proven range")
            return false
        })
        XCTAssertFalse(selected.addressesInsertion(value: "seed", focused: { true }))
    }

    @MainActor func testWebDocumentSelectionIdentifiesTheFieldBehindItsStaticText() {
        let document = AXUIElementCreateApplication(21), label = AXUIElementCreateApplication(22)
        let field = AXUIElementCreateApplication(23), other = AXUIElementCreateApplication(24)
        var a: UInt8 = 1, b: UInt8 = 2
        let start = AXTextMarkerCreate(kCFAllocatorDefault, &a, 1)
        let end = AXTextMarkerCreate(kCFAllocatorDefault, &b, 1)
        let selection = AXTextMarkerRangeCreate(kCFAllocatorDefault, start, end)
        var last: AXUIElement? = label
        let query = NativeDocumentLocation.Query(attribute: { node, key in
            if node == document, key == "AXSelectedTextMarkerRange" { return selection }
            if node == label, key == "AXEditableAncestor" { return field }
            return nil
        }, markerOwner: { node, position in
            guard node == document else { return nil }
            return CFEqual(position, start) ? label : last
        }, clock: { 0 })
        XCTAssertEqual(NativeWebKitRangeInsertion.selectedEditor(in: document, using: query), field)
        last = other
        XCTAssertNil(NativeWebKitRangeInsertion.selectedEditor(in: document, using: query))
        last = nil
        XCTAssertNil(NativeWebKitRangeInsertion.selectedEditor(in: document, using: query))
    }

    @MainActor func testMarkedRangeUsesTheWindowsCurrentEditorWithoutRequiringKeyEventDelivery() throws {
        let window = AXUIElementCreateApplication(21)
        let editor = AXUIElementCreateApplication(22)
        let other = AXUIElementCreateApplication(23)
        var state = NativeReceiverSnapshot(
            windowRoute: "no", focus: editor, ancestors: [], foreground: false, window: window,
            windowRouteBeforeDelivery: "yes", focusedWindowRead: .value(window),
            rawFocus: editor, rawFocusOwner: window, rawLocalFocus: true)
        var lookups = 0
        func lookup() -> AXUIElement? {
            NativeWebKitRangeInsertion.currentEditor(state, in: window) { lookups += 1; return editor }
        }
        XCTAssertEqual(lookup(), editor)
        state.rawFocusOwner = other
        XCTAssertNil(lookup())
        state.rawFocusOwner = window
        state.rawLocalFocus = false
        XCTAssertNil(lookup())
        state = NativeReceiverSnapshot(
            windowRoute: "no", focus: nil, ancestors: [], foreground: false, window: window,
            windowRouteBeforeDelivery: "yes", focusedWindowRead: .value(window))
        XCTAssertNil(lookup(), "A failed AX request is not an absent focus report")
        XCTAssertEqual(lookups, 0)

        state.focusReportAbsent = true
        XCTAssertEqual(lookup(), editor)
        state.focusedWindowRead = .value(other)
        XCTAssertNil(lookup())
        state.focusedWindowRead = .unavailable(.cannotComplete)
        XCTAssertNil(lookup())
        state.focusedWindowRead = .value(window)
        state.scopeRoute = "no"
        XCTAssertNil(lookup())
        XCTAssertEqual(lookups, 1)
    }

    @MainActor func testTypingReplacesTheEntirePreeditEvenWhenTheCaretIsAtItsEnd() throws {
        typealias Insert = NativeWebKitRangeInsertion
        var marked = CFRange(location: 1, length: 2)
        let raw = try XCTUnwrap(AXValueCreate(.cfRange, &marked))
        let value = "S拼音eed"
        for (offset, length) in [(3, 0), (1, 2), (2, 1)] {
            let selection = Insert.Selection(value: value, range: NSRange(location: offset, length: length))
            let edit = selection.forInsertion(mark: raw)
            XCTAssertEqual((value as NSString).replacingCharacters(in: edit.range, with: "湖"), "S湖eed")
            XCTAssertEqual(selection.forInsertion(mark: nil).range, selection.range)
            for observed in ["S湖eed", value] {  // WebKit can acknowledge a canceled beforeinput.
                var calls = 0
                let result = try Insert.deliver(
                    sample: { edit }, text: "湖", onDispatch: { try $0() }, onPosted: {},
                    invoke: { params in
                        calls += 1
                        let encoded = (params as NSDictionary)["AXReplacementRange"].map { $0 as CFTypeRef }
                        XCTAssertTrue(encoded.map { CFEqual($0, raw) } == true)
                        return (.success, kCFBooleanTrue)
                    }, observe: { observed })
                XCTAssertEqual(calls, 1)
                XCTAssertFalse(result.verified, "The field value cannot confirm an input method commit")
                XCTAssertEqual(result.detail.contains("value matched"), observed == "S湖eed")
            }
        }
    }

    func testMissingOrEmptyMarksDoNotTriggerWindowProviderQualification() throws {
        XCTAssertNil(NativeWebKitRangeInsertion.activeMark(nil))
        XCTAssertNil(NativeWebKitRangeInsertion.activeMark("bad" as CFString))
        for (i, n) in [(NSNotFound, 0), (3, 0), (-1, 2), (3, -1), (1, Int.max), (Int.max, 1)] {
            var span = CFRange(location: i, length: n)
            let mark = try XCTUnwrap(AXValueCreate(.cfRange, &span))
            XCTAssertNil(NativeWebKitRangeInsertion.activeMark(mark))
        }
    }

    func testUnrelatedOrMalformedMarksCannotTakeOverTheSelection() throws {
        typealias Selection = NativeWebKitRangeInsertion.Selection
        let caret = Selection(value: "S🙂eed", range: NSRange(location: 3, length: 0))
        for (i, n) in [(0, 1), (2, 1), (3, 0), (1, 1), (-1, 2), (3, Int.max), (Int.max, 3)] {
            var span = CFRange(location: i, length: n)
            let mark = try XCTUnwrap(AXValueCreate(.cfRange, &span))
            XCTAssertEqual(caret.forInsertion(mark: mark).range, caret.range)
        }
        XCTAssertEqual(caret.forInsertion(mark: "bad" as CFString).range, caret.range)
    }

    func testPlainTextAreaKeyboardReplacementSelectsTheWholeLiteralDespitePartialSelection() {
        typealias Selection = NativeWebKitRangeInsertion.Selection
        for value in ["Seed", "甲🙂e\u{301}"] {
            let selected = Selection(value: value, range: NSRange(location: 1, length: 2))
            let result = Selection.forKeyboardReplacement(value: value, plain: { selected }) {
                XCTFail("A plain textarea can have no body markers or Edit menu")
                return nil
            }
            XCTAssertEqual(result?.range, NSRange(location: 0, length: value.utf16.count))
            XCTAssertEqual(result?.value, value)
        }
    }

    func testKeyboardReplacementPreservesIndependentBodyProofAndLiteralIdentity() {
        typealias Selection = NativeWebKitRangeInsertion.Selection
        let body = Selection(value: "Body", range: NSRange(location: 0, length: 4))
        XCTAssertEqual(Selection.forKeyboardReplacement(value: "Body", plain: { nil }) { body }?.range, body.range)
        let changed = Selection(value: "é", range: NSRange(location: 0, length: 1))
        XCTAssertNil(Selection.forKeyboardReplacement(value: "e\u{301}", plain: { changed }) { nil })
        XCTAssertNil(Selection.forKeyboardReplacement(value: "", plain: {
            XCTFail("An empty control has no replacement extent")
            return nil
        }) { nil })
    }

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

    func testSingleLineValueCanLiveOnTheFieldAboveAnOwnedEmptyLayoutGroup() {
        func qualifies(
            value: String = "Seed", role: String = kAXTextFieldRole, subrole: String? = nil,
            group: String? = "AXEmptyGroup", owned: Bool = true
        ) -> Bool {
            NativeWebKitRangeInsertion.representsFieldWithoutTextLeaf(
                value: value, field: .init(role: role, subrole: subrole), subrole: group, ownedByField: owned)
        }
        XCTAssertTrue(qualifies())
        XCTAssertTrue(qualifies(value: "甲👩🏼‍💻乙"))
        XCTAssertFalse(qualifies(group: nil))
        XCTAssertFalse(qualifies(owned: false))
        XCTAssertFalse(qualifies(role: kAXTextAreaRole))
        XCTAssertFalse(qualifies(subrole: kAXSearchFieldSubrole))
        XCTAssertTrue(qualifies(value: "", group: nil, owned: false))
    }

    func testDirectSingleLineReplacementNeedsANonemptyOriginalLiteralAndIgnoresTheCaret() {
        typealias Selection = NativeWebKitRangeInsertion.Selection
        func full(_ value: String, current: String, subrole: String? = nil) -> NSRange? {
            Selection.forRangeReplacement(
                role: kAXTextFieldRole, value: value, plain: {
                    (.init(role: kAXTextFieldRole, subrole: subrole),
                     .init(value: current, range: NSRange(location: 1, length: 0)))
                }, body: {
                    XCTFail("A single-line field does not use body markers")
                    return nil
                })?.range
        }
        XCTAssertEqual(full("甲👩🏼‍💻乙", current: "甲👩🏼‍💻乙"), NSRange(location: 0, length: 9))
        XCTAssertNil(full("Seed", current: "Seed", subrole: kAXSearchFieldSubrole))
        XCTAssertNil(full("é", current: "e\u{301}"))
        for role in [kAXTextAreaRole, kAXTextFieldRole, kAXGroupRole] {
            let body = Selection(value: "rich", range: NSRange(location: 0, length: 4))
            let selected = Selection.forRangeReplacement(
                role: role, value: role == kAXTextFieldRole ? "" : "rich",
                plain: { XCTFail("This case cannot qualify as a single-line replacement"); return nil },
                body: { body })
            XCTAssertEqual(selected?.range, role == kAXTextAreaRole ? body.range : nil)
        }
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

    func testKeyboardReplacementUsesTheEditableMarkerSpanAtAProvedParagraphEnd() throws {
        typealias Selection = NativeWebKitRangeInsertion.Selection
        for literal in ["lead\ntail", "甲🙂\ne\u{301}\nab"] {
            let display = literal + "\n"
            let count = display.utf16.count
            let whole = try XCTUnwrap(Selection.paragraph(
                value: display, characterCount: count, markerText: literal,
                line: CFRange(location: count - 3, length: 2), throughEnd: literal, terminalBreak: false))
            XCTAssertEqual(whole.value, display)
            XCTAssertEqual(whole.range, NSRange(location: 0, length: literal.utf16.count))
            func selected(_ length: Int, _ text: String) throws -> Bool {
                var range = CFRange(location: 0, length: length)
                let nativeRange = try XCTUnwrap(AXValueCreate(.cfRange, &range))
                return whole.isCurrent { attribute in
                    switch attribute {
                    case kAXNumberOfCharactersAttribute: return .value(NSNumber(value: count))
                    case kAXValueAttribute: return .value(display as CFString)
                    case kAXSelectedTextRangeAttribute: return .value(nativeRange)
                    case kAXSelectedTextAttribute: return .value(text as CFString)
                    default: return .unsupported
                    }
                }
            }
            XCTAssertTrue(try selected(count - 1, literal))
            XCTAssertFalse(try selected(0, ""))
            XCTAssertFalse(try selected(count - 1, "lead"))
        }
    }

    func testLineFeedOnlyControlCanOwnTheSelectionWithoutAStaticMirror() {
        typealias Selection = NativeWebKitRangeInsertion.Selection
        let caret = Selection(value: "\n", range: NSRange(location: 0, length: 0))
        func sample(marker: String = "\u{fffc}", ownsMarkers: Bool = true, current: Selection?) -> Selection? {
            Selection.wrappedControl(
                value: "\n", characterCount: 1, markerText: marker, ownsMarkers: ownsMarkers, current: { current })
        }
        XCTAssertEqual(sample(current: caret)?.range, NSRange(location: 0, length: 1))
        XCTAssertNil(sample(current: nil))
        XCTAssertNil(sample(ownsMarkers: false, current: caret))
        XCTAssertNil(sample(marker: "", current: caret))
        XCTAssertNil(sample(current: Selection(value: "x", range: caret.range)))
        XCTAssertNil(Selection.whole(value: "\n", characterCount: 1, markerText: "\u{fffc}"))
    }

    func testFinalLineCanDisagreeWithTheFlattenedCountAndElementMarker() {
        typealias Selection = NativeWebKitRangeInsertion.Selection
        for (display, marker, expected, start) in [
            ("lead\n\ntail\n\n", "lead\n\ntail", "lead\n\ntail", 6),
            ("lead\nBoldtail\n", "lead\nBold", "lead\nBoldtail", 5),
            ("lead\ntail\n", "lead\nta", "lead\ntail", 5),
        ] {
            let whole = Selection.paragraph(
                value: display, characterCount: display.utf16.count, markerText: marker,
                line: CFRange(location: start, length: expected.utf16.count - start), throughEnd: expected,
                terminalBreak: false)
            XCTAssertEqual(whole?.range, NSRange(location: 0, length: expected.utf16.count), display)
        }
    }

    func testBreakMarkersKeepEarlierBlankLinesAndDoNotShortenPlainText() {
        typealias Selection = NativeWebKitRangeInsertion.Selection
        for display in ["lead\ntail\n", "lead\ntail\n\n", "lead\ntail\n\n\n"] {
            let count = display.utf16.count
            let whole = Selection.paragraph(
                value: display, characterCount: count, markerText: display,
                line: CFRange(location: count - 1, length: 1), throughEnd: String(display.dropLast()),
                terminalBreak: true)
            XCTAssertEqual(whole?.range, NSRange(location: 0, length: count - 1))
            let exact = Selection.whole(value: display, characterCount: count, markerText: display)
            XCTAssertEqual(exact?.range.length, count)
        }
    }

    func testParagraphExceptionCannotShortenAnOrdinaryRangeEditOrAnUnrelatedLiteral() {
        typealias Selection = NativeWebKitRangeInsertion.Selection
        let literal = "lead\ntail"
        XCTAssertNil(Selection.whole(value: literal + "\n", characterCount: 10, markerText: literal))
        func attempt(_ display: String, _ marker: String, _ location: Int, _ length: Int, _ text: String) -> Selection? {
            Selection.paragraph(
                value: display, characterCount: display.utf16.count, markerText: marker,
                line: CFRange(location: location, length: length), throughEnd: text, terminalBreak: false)
        }
        for display in [literal + "!", literal + "\n\n\n", "lead\nxail\n", " " + literal] {
            XCTAssertNil(attempt(display, literal, 5, 4, literal))
        }
        for (location, length) in [(0, 0), (5, 3), (-1, 10), (Int.max, 1), (5, Int.max)] {
            XCTAssertNil(attempt(literal + "\n", literal, location, length, literal))
        }
        XCTAssertNil(attempt(literal + "\n", "lead", 5, 4, literal))
        XCTAssertNil(attempt(literal + "\n", literal, 5, 4, "lead\nxxxx"))
        XCTAssertNil(attempt(literal + "\n", "lead\nxxxx", 5, 4, literal))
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

    @MainActor func testFocusLossDuringDependencyChecksStopsBeforeDispatch() throws {
        let empty = NativeWebKitRangeInsertion.Selection(value: "", range: NSRange(location: 0, length: 0))
        var focused = true, marked = false, invoked = false
        XCTAssertThrowsError(try NativeWebKitRangeInsertion.deliver(
            sample: {
                guard empty.addressesInsertion(value: "", focused: { focused }) else {
                    throw NativeRouteUnavailable(description: "The adjacent field now owns the selection")
                }
                return empty
            }, text: "LakeX", onDispatch: { finalCheck in
                focused = false
                try finalCheck()
                marked = true
            }, onPosted: {}, invoke: { _ in
                invoked = true
                return (.success, kCFBooleanTrue)
            }, observe: { nil }
        )) { XCTAssertTrue($0 is NativeRouteUnavailable) }
        XCTAssertFalse(marked)
        XCTAssertFalse(invoked)
    }

    @MainActor func testChangedSelectionIsReadAfterDependencyChecksAndBeforeTheDispatchMark() throws {
        var order: [String] = []
        let result = try NativeWebKitRangeInsertion.deliver(
            sample: {
                let length = order.isEmpty ? 0 : 2
                order.append("sample")
                return .init(value: "Seed", range: NSRange(location: 1, length: length))
            }, text: "X", onDispatch: { finalCheck in
                order.append("scope")
                try finalCheck()
                order.append("mark")
            }, onPosted: {}, invoke: { _ in
                order.append("edit")
                return (.success, kCFBooleanTrue)
            }, observe: { "SXd" })
        XCTAssertTrue(result.verified)
        XCTAssertEqual(order, ["scope", "sample", "mark", "edit"])
    }

    @MainActor func testAcknowledgedRangeEditVerifiesOnlyTheObservedChangedValue() throws {
        let before = "甲🙂ab END", text = "地图🙂"
        let selection = NativeWebKitRangeInsertion.Selection(value: before, range: NSRange(location: 1, length: 3))
        for (observed, verified) in [("甲地图🙂b END", true), (before, false)] {
            var order = [String]()
            let result = try NativeWebKitRangeInsertion.deliver(
                sample: { selection }, text: text, onDispatch: { try $0(); order.append("barrier") },
                onPosted: { order.append("posted") },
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
            sample: { selection }, text: "same", onDispatch: { try $0() }, onPosted: {},
            invoke: { _ in (.success, kCFBooleanTrue) },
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
                sample: { selection }, text: "new", onDispatch: { try $0() },
                onPosted: { XCTFail("Unconfirmed result was counted") },
                invoke: { _ in invocations += 1; return reply }, observe: { XCTFail("Unexpected observation"); return nil }
            )) { error in
                XCTAssertEqual((error as? DriverError)?.code, .executionUnknown)
                XCTAssertEqual((error as? DriverError)?.effect, .possible)
            }
            XCTAssertEqual(invocations, 1)
        }
    }
}
