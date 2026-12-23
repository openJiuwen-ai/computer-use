// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeChromiumRangeReplacementTests: XCTestCase {
    @MainActor func testCoveredEditorSelectionAndFocusUseTheSameRefreshedReceiver() {
        let field = AXUIElementCreateApplication(901), neighbor = AXUIElementCreateApplication(902)
        let full = NativeTextSelection(count: 4, location: 0, length: 4)
        for focused in [field, neighbor] {
            for changed in [NativeTextSelection(count: 4, location: 1, length: 0),
                            NativeTextSelection(count: 4, location: 1, length: 2)] {
                var visible = full, focus = CFEqual(focused, field) ? neighbor : field
                var reads = 0
                let result = SampleNativeInputRoutesPass.originalValueFocus(
                    field, foreground: false, text: "LakeP", refresh: {
                        visible = changed
                        focus = focused
                    }, sample: {
                        reads += 1
                        return .init(windowRoute: "yes", focus: focus, ancestors: [], foreground: false)
                    }, canPrepare: { CFEqual(focused, neighbor) })
                XCTAssertEqual(visible, changed)
                XCTAssertEqual(reads, 1)
                XCTAssertEqual(result?.state.focus, focused)
                XCTAssertEqual(result?.phase, CFEqual(focused, field) ? .current : .prepare)
            }
        }
    }

    @MainActor func testBlurredOriginalValueOffersOnlyBackgroundFocusWithoutClaimingSelection() {
        let field = AXUIElementCreateApplication(901), neighbor = AXUIElementCreateApplication(902)
        func phase(_ focus: AXUIElement?, _ foreground: Bool, _ text: String, _ writable: Bool,
                   nowActive: Bool = false) -> SampleNativeInputRoutesPass.ValueEditFocus? {
            SampleNativeInputRoutesPass.originalValueFocus(field, foreground: foreground, text: text, refresh: {
                XCTAssertFalse(foreground || text.isEmpty)
            }, sample: {
                .init(windowRoute: "yes", focus: focus, ancestors: [], foreground: foreground || nowActive)
            }, canPrepare: {
                XCTAssertFalse(foreground || nowActive || text.isEmpty || focus == field)
                return writable
            })?.phase
        }
        XCTAssertEqual(phase(neighbor, false, "LakeP", true), .prepare)
        XCTAssertEqual(phase(nil, false, "LakeP", true), .prepare)
        XCTAssertNil(phase(neighbor, false, "LakeP", false))
        XCTAssertNil(phase(nil, false, "LakeP", false))
        XCTAssertNil(phase(neighbor, true, "LakeP", true))
        XCTAssertNil(phase(neighbor, false, "LakeP", true, nowActive: true))
        XCTAssertNil(phase(neighbor, false, "", true))
        XCTAssertEqual(phase(field, true, "LakeP", false), .current)
        XCTAssertEqual(phase(field, false, "", false), .current)
    }

    @MainActor func testEditableOwnerUsesProviderDeclarationAndTheOutermostRangeOrigin() {
        let names = ["AXEditableAncestor", "AXHighestEditableAncestor"]
        func qualifies(_ published: [String]?, _ nearest: Int?, _ highest: Int?) -> Bool {
            NativeChromiumRangeReplacement.ownsEditor(element: 2, attributes: published, ancestor: nearest, highest: highest)
        }
        XCTAssertTrue(qualifies(names, 2, 2))
        XCTAssertFalse(qualifies([], 2, 2))   // ARIA textbox without an editable DOM host.
        XCTAssertFalse(qualifies(names, 1, 1)) // Focused child of the editor.
        XCTAssertFalse(qualifies(names, 2, 1)) // Nested textbox; numeric offsets refer to the outer editor.
        XCTAssertFalse(qualifies(names, 2, nil))
    }

    @MainActor func testOnlyAConfirmedCompetingSelectionDeniesLayoutTyping() {
        let matches = NativeTextMarkerSelection.selectionOwnership(start:end:)
        XCTAssertNil(matches(nil, nil))
        XCTAssertNil(matches(nil, true))
        XCTAssertEqual(matches(true, true), true) // The current caret can belong to a nested editing host.
        XCTAssertEqual(matches(false, false), false) // The reported active descendant is not the DOM editor.
        XCTAssertEqual(matches(nil, false), false)
    }

    @MainActor func testDocumentSelectionMustBelongToTheOriginalEditor() {
        let hosts = ["bold": "editor", "italic": "editor", "otherText": "otherEditor"]
        func owns(_ node: String) -> Bool {
            NativeTextMarkerSelection.ownsPosition(node, editor: "editor") { hosts[$0] } == true
        }
        XCTAssertTrue(owns("editor"))
        XCTAssertTrue(owns("bold") && owns("italic"))
        XCTAssertFalse(owns("bold") && owns("otherText"))
        XCTAssertFalse(owns("combo")) // Actual caret while the AX focused element is an ARIA active descendant.
    }

    @MainActor func testReadonlyConflictDoesNotRequireAnUnrelatedValueSetter() {
        func refused(_ direct: Bool?, _ selected: Bool?, _ value: Bool?) -> Bool {
            NativeChromiumRangeReplacement.readOnly(explicit: direct, selectedTextWritable: selected) { value }
        }
        XCTAssertTrue(refused(true, true, true))
        XCTAssertTrue(refused(nil, false, false))
        XCTAssertFalse(refused(nil, true, false))
        XCTAssertFalse(refused(nil, false, true))
        XCTAssertFalse(refused(nil, false, nil))
        XCTAssertFalse(refused(nil, nil, false))
        XCTAssertFalse(refused(false, false, false))
    }

    @MainActor func testWholeFieldUsesTheActualUTF16ExtentIncludingZero() {
        func value(_ text: String, _ count: CFTypeRef) -> String? {
            NativeChromiumRangeReplacement.wholeValue {
                switch $0 {
                case kAXValueAttribute: .value(text as CFString)
                case kAXNumberOfCharactersAttribute: .value(count)
                default: .unsupported
                }
            }
        }
        XCTAssertEqual(value("", NSNumber(value: 0)), "")
        XCTAssertEqual(value("x🙂", NSNumber(value: 3)), "x🙂")
        XCTAssertNil(value("x🙂", NSNumber(value: 2)))
        XCTAssertNil(value("x", kCFBooleanTrue))
    }

    @MainActor func testWholeUTF16RangeIsSentOnceAndVerifiedAfterRendererUpdates() async throws {
        let original = "甲🙂e\u{301}"
        let replacement = "乙🙂e\u{301}"
        var events = [String]()
        var visible = original
        let result = try await NativeChromiumRangeReplacement.commit(
            original: original, text: replacement, onDispatch: { events.append("barrier") },
            onPosted: { events.append("posted") }, invoke: { parameters in
                events.append("invoke")
                let arguments = parameters as NSDictionary
                let text = arguments["AXReplacementText"] as? String
                XCTAssertTrue(text?.utf16.elementsEqual(replacement.utf16) == true)
                if let raw = arguments["AXReplacementRange"].map({ $0 as CFTypeRef }),
                    CFGetTypeID(raw) == AXValueGetTypeID()
                {
                    var range = CFRange()
                    XCTAssertTrue(AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cfRange, &range))
                    XCTAssertEqual(range.location, 0)
                    XCTAssertEqual(range.length, 5)
                } else { XCTFail("Missing UTF-16 range") }
                return (.success, kCFBooleanTrue)
            }, observe: { events.append("read"); return visible }, wait: {
                events.append("wait")
                visible = replacement
                return true
            })
        XCTAssertTrue(result.verified)
        XCTAssertEqual(events, ["barrier", "invoke", "posted", "read", "wait", "read"])
    }

    @MainActor func testUnchangedValueAndCanonicallyEquivalentButDifferentLiteralAreUnconfirmed() async {
        for observed in ["original", "é", nil] {
            var sends = 0, waits = 0
            do {
                _ = try await NativeChromiumRangeReplacement.commit(
                    original: "original", text: "e\u{301}", onDispatch: {}, onPosted: {}, invoke: { _ in
                        sends += 1
                        return (.success, kCFBooleanTrue)
                    }, observe: { observed }, wait: { waits += 1; return false })
                XCTFail("An acknowledged edit without the requested literal must report an uncertain effect")
            } catch {
                XCTAssertEqual((error as? DriverError)?.code, .executionUnknown)
                XCTAssertEqual((error as? DriverError)?.effect, .possible)
            }
            XCTAssertEqual(sends, 1)
            XCTAssertLessThanOrEqual(waits, 1)
        }
    }

    @MainActor func testMissingMalformedAndFalseAcknowledgementsCannotReplayTheEdit() async {
        let replies: [(AXError, CFTypeRef?)] = [
            (.cannotComplete, nil), (.success, nil), (.success, NSNumber(value: 1)), (.success, kCFBooleanFalse),
        ]
        for reply in replies {
            var sends = 0
            do {
                _ = try await NativeChromiumRangeReplacement.commit(
                    original: "old", text: "new", onDispatch: {}, onPosted: {},
                    invoke: { _ in sends += 1; return reply }, observe: { nil }, wait: { false })
                XCTFail("An unconfirmed transport response must retain its possible edit")
            } catch {
                XCTAssertEqual((error as? DriverError)?.code, .executionUnknown)
                XCTAssertEqual((error as? DriverError)?.effect, .possible)
            }
            XCTAssertEqual(sends, 1)
        }
    }

    @MainActor func testSameValueCannotConfirmAnEdit() async throws {
        var sends = 0
        let result = try await NativeChromiumRangeReplacement.commit(
            original: "same", text: "same", onDispatch: {}, onPosted: {},
            invoke: { _ in sends += 1; return (.success, kCFBooleanTrue) },
            observe: { "same" }, wait: { false })
        XCTAssertEqual(sends, 1)
        XCTAssertFalse(result.verified)
    }

    @MainActor func testCancellationWhileWaitingPreservesTheSingleAcknowledgedDispatch() async {
        var sends = 0, posts = 0
        do {
            _ = try await NativeChromiumRangeReplacement.commit(
                original: "old", text: "new", onDispatch: {}, onPosted: { posts += 1 },
                invoke: { _ in sends += 1; return (.success, kCFBooleanTrue) },
                observe: { "old" }, wait: { throw CancellationError() })
            XCTFail("Expected the observation wait to propagate cancellation")
        } catch {
            XCTAssertTrue(error is CancellationError)
        }
        XCTAssertEqual(sends, 1)
        XCTAssertEqual(posts, 1)
    }

    @MainActor func testRefusalAtReceiverBoundaryPreventsDispatch() async {
        do {
            _ = try await NativeChromiumRangeReplacement.commit(
                original: "old", text: "new",
                onDispatch: { throw DriverError("receiver changed", code: .staleTarget) },
                onPosted: { XCTFail("Unexpected post") },
                invoke: { _ in XCTFail("Unexpected input"); return (.success, kCFBooleanTrue) },
                observe: { XCTFail("Unexpected observation"); return nil }, wait: { false })
            XCTFail("Missing receiver error")
        } catch {
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }
    }
}
