// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeReceiverFocusProbeTests: XCTestCase {
    @MainActor private final class Editor {
        var role = kAXTextFieldRole
        var subrole: String?
        var value = "🌉 Alpha"
        var selection = CFRange(location: 2, length: 0)
        var protection: AXRead<CFTypeRef> = .unsupported
        var marked = false
        var advertisesValue = true
        var rangeFailure: AXRead<CFTypeRef>?
        var valueReads = 0

        func sample() -> NativeReceiverFocusProbe.EditorState? {
            NativeReceiverFocusProbe.editorState { key in
                switch key {
                case kAXRoleAttribute: return .value(role as CFString)
                case kAXSubroleAttribute: return subrole.map { .value($0 as CFString) } ?? .unsupported
                case kAXEnabledAttribute: return .value(kCFBooleanTrue)
                case "AXProtectedContent": return protection
                case "AXTextInputMarkedRange" where marked:
                    var range = CFRange(location: 2, length: 1)
                    return .value(AXValueCreate(.cfRange, &range)!)
                case kAXNumberOfCharactersAttribute: return .value(value.utf16.count as NSNumber)
                case kAXValueAttribute:
                    valueReads += 1
                    return advertisesValue ? .value(value as CFString) : .unsupported
                case kAXSelectedTextRangeAttribute: return rangeFailure ?? .value(AXValueCreate(.cfRange, &selection)!)
                case kAXParentAttribute, kAXSelectedTextAttribute:
                    XCTFail("Timing should not rediscover a bridge or copy the selected text")
                    return .unsupported
                default: return .unsupported
                }
            }
        }
    }

    func testResponsiveOrdinaryEditorDoesNotNeedPressOrWritableSelectionToStopWaiting() async throws {
        for role in [kAXTextFieldRole, kAXTextAreaRole, kAXComboBoxRole] {
            for value in ["", "Some text"] {
                let editor = Editor()
                editor.role = role
                editor.value = value
                editor.selection = CFRange()
                var elapsed = 0.0
                let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
                let result = try await wait.poll(unchanged: { true }, editorState: editor.sample, verify: { false })
                XCTAssertEqual(result.outcome, .unchanged)
                XCTAssertEqual(result.observeUntil, 0.18, accuracy: 0.001)
                if role == kAXTextAreaRole { XCTAssertEqual(editor.valueReads, 0) }
            }
        }
    }

    func testEarlyTextOrSelectionChangeLetsTheOriginalOperationComplete() async throws {
        for change in ["sameLength", "caret", "selection", "timeout"] {
            let editor = Editor()
            var elapsed = 0.0
            let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
            let result = try await wait.poll(
                unchanged: { elapsed < 0.26 }, editorState: editor.sample,
                verify: {
                    if elapsed >= 0.02 {
                        switch change {
                        case "sameLength": editor.value = "🌉 Omega"
                        case "caret": editor.selection = CFRange()
                        case "selection": editor.selection = CFRange(location: 2, length: 3)
                        default: editor.rangeFailure = .unavailable(.cannotComplete)
                        }
                    }
                    return elapsed >= 0.26
                })
            XCTAssertEqual(result.outcome, .ready, change)
        }
    }

    func testNeverReadProtectedOrUnrelatedContentForTiming() {
        let editor = Editor()
        editor.role = kAXButtonRole
        XCTAssertNil(editor.sample())
        editor.role = kAXTextFieldRole
        editor.subrole = kAXSecureTextFieldSubrole
        XCTAssertNil(editor.sample())
        editor.subrole = nil
        editor.protection = .value(kCFBooleanTrue)
        XCTAssertNil(editor.sample())
        editor.protection = .unavailable(.cannotComplete)
        XCTAssertNil(editor.sample())
        XCTAssertEqual(editor.valueReads, 0)
    }

    func testUnsupportedOptionalRangeDiffersFromMalformedOrSlowEvidence() {
        let editor = Editor()
        editor.rangeFailure = .unsupported
        XCTAssertNotNil(editor.sample())
        editor.rangeFailure = .unavailable(.cannotComplete)
        XCTAssertNil(editor.sample())
        editor.rangeFailure = nil
        for position in [-1, Int.max] {
            editor.selection = CFRange(location: position, length: 0)
            XCTAssertNil(editor.sample())
        }
    }

    func testNoFullValueNeededForLargeOrRangeOnlyEditors() throws {
        let editor = Editor()
        editor.value = String(repeating: "A", count: 100_000)
        let first = try XCTUnwrap(editor.sample())
        XCTAssertNil(first.value)
        XCTAssertEqual(editor.valueReads, 0)
        editor.selection.location += 1
        XCTAssertNotEqual(editor.sample(), first)
        editor.value = "Alpha"
        editor.advertisesValue = false
        let last = try XCTUnwrap(editor.sample())
        XCTAssertNil(last.value)
        XCTAssertEqual(last.selection.count, 5)
    }

    func testTextCompositionDoesNotLookLikeAnIdleEditor() {
        let editor = Editor()
        editor.marked = true
        for role in [kAXTextFieldRole, kAXTextAreaRole, kAXComboBoxRole] {
            editor.role = role
            XCTAssertNil(editor.sample())
        }
        XCTAssertEqual(editor.valueReads, 0)
    }
}
