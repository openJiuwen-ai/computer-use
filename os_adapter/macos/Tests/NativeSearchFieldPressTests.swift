// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeSearchFieldPressTests: XCTestCase {
    private func application(_ pid: pid_t) -> AXUIElement { AXUIElementCreateApplication(pid) }

    @MainActor private final class Field {
        let root = AXUIElementCreateApplication(1301)
        let window = AXUIElementCreateApplication(1302)
        let group = AXUIElementCreateApplication(1303)
        let nested = AXUIElementCreateApplication(1304)
        let field = AXUIElementCreateApplication(1305)
        let other = AXUIElementCreateApplication(1306)
        var fieldParent: AXUIElement?
        var previousRole = kAXGroupRole
        var enabled: Bool? = true
        var active: Bool? = true
        var value: String? = ""
        var selectedText: String? = ""
        var selection = CFRange()
        var subrole: String? = "AXSearchField"
        var actions: [String]? = [kAXPressAction, kAXCancelAction]
        var rangeWritable: Bool? = true

        init() { fieldParent = group }

        func context(_ purpose: NativeReceiverFocusProbe.Purpose, previous: AXUIElement? = nil)
            -> NativeReceiverFocusProbe.TextContext?
        {
            let probe = NativeReceiverFocusProbe(root: root, window: window, previous: previous ?? group, field: field)
            return probe.textGroup(
                for: purpose,
                read: { node, key in
                    switch key {
                    case kAXRoleAttribute: return (node == field ? kAXTextFieldRole : previousRole) as CFString
                    case kAXSubroleAttribute:
                        if node == field { return subrole as CFString? }
                        if node == group || node == other { return "iOSContentGroup" as CFString }
                    case kAXParentAttribute: return node == field ? fieldParent : group
                    case kAXValueAttribute: return value as CFString?
                    case kAXNumberOfCharactersAttribute: return value?.utf16.count as NSNumber?
                    case kAXSelectedTextAttribute: return selectedText as CFString?
                    case kAXSelectedTextRangeAttribute: return AXValueCreate(.cfRange, &selection)
                    case kAXEnabledAttribute: return enabled as NSNumber?
                    case kAXFrontmostAttribute: return active as NSNumber?
                    default: break
                    }
                    return nil
                }, actions: { _ in actions }, rangeWritable: { _ in rangeWritable })
        }
    }

    func testOnlyEnabledBridgedFieldsOfTheActiveContentGroupQualify() {
        let sample = Field()
        for purpose in [NativeReceiverFocusProbe.Purpose.focusTiming, .searchPress] {
            XCTAssertEqual(sample.context(purpose)?.group, sample.group)
            XCTAssertEqual(sample.context(purpose, previous: sample.nested)?.group, sample.group)
            XCTAssertNil(sample.context(purpose, previous: sample.other))
            for parent in [nil, sample.field, sample.window, sample.other] {
                sample.fieldParent = parent
                XCTAssertNil(sample.context(purpose))
            }
            sample.fieldParent = sample.group
            for flag in [nil, false] {
                sample.enabled = flag
                XCTAssertNil(sample.context(purpose))
                sample.enabled = true
                sample.active = flag
                XCTAssertNil(sample.context(purpose))
                sample.active = true
            }
            sample.previousRole = kAXTextFieldRole
            XCTAssertNil(sample.context(purpose))
            sample.previousRole = kAXGroupRole
            sample.value = nil
            XCTAssertNil(sample.context(purpose))
            sample.value = ""
        }
    }

    func testRevisitingBridgedSearchKeepsBothOptionsButDoesNotReuseChangedText() throws {
        let sample = Field()
        for text in ["existing query", "地铁北京站", "🌉 San Francisco"] {
            sample.value = text
            let first = try XCTUnwrap(sample.context(.focusTiming, previous: sample.nested))
            XCTAssertEqual(sample.context(.searchPress, previous: sample.nested), first)
            XCTAssertEqual(first.value, text)
            XCTAssertNil(sample.context(.searchPress, previous: sample.other))
            XCTAssertNil(sample.context(.focusTiming, previous: sample.other))
            sample.value = text + "1"
            XCTAssertNotEqual(sample.context(.searchPress), first)
            XCTAssertNotEqual(sample.context(.focusTiming), first)
        }
    }

    func testRangeAndCountAloneDoNotAcceleratePastLateFocusToAnUnrelatedPress() async throws {
        // This provider accepts the focus request but opens a panel if pressed.
        let sample = Field()
        sample.value = "Prior query"
        for selected in [nil, "inconsistent"] {
            sample.selectedText = selected
            XCTAssertNil(sample.context(.focusTiming))
            XCTAssertNotNil(sample.context(.searchPress))
            var elapsed = 0.0
            let wait = NativeReceiverWait(now: { elapsed }, pause: { elapsed += $0 })
            let first = try await wait.poll(
                unchanged: { elapsed < 0.9 }, responsiveFocus: { sample.context(.focusTiming) != nil },
                verify: { elapsed >= 0.9 })
            let result = try await wait.observeHandoff(
                until: first.observeUntil, unchanged: { elapsed < 0.9 }, verify: { elapsed >= 0.9 })
            XCTAssertEqual(result, .ready, "the original setter must get a chance before pressing")
        }
    }

    func testCaretOrSelectionProgressRetiresTheShortcutWithoutRejectingTheSearch() throws {
        let sample = Field()
        sample.value = "🌉 San Francisco"
        let initial = try XCTUnwrap(sample.context(.focusTiming))
        let press = try XCTUnwrap(sample.context(.searchPress))
        sample.selection = CFRange(location: 2, length: 0)
        XCTAssertNotEqual(try XCTUnwrap(sample.context(.focusTiming)), initial)
        XCTAssertNotEqual(try XCTUnwrap(sample.context(.searchPress)), press)
        sample.selection = CFRange(location: 0, length: 2)
        sample.selectedText = "🌉"
        XCTAssertNotEqual(try XCTUnwrap(sample.context(.focusTiming)), initial)
        sample.selectedText = "🌟"
        XCTAssertNil(sample.context(.focusTiming))
        for position in [-1, Int.max] {
            sample.selection = CFRange(location: position, length: 0)
            sample.selectedText = ""
            XCTAssertNil(sample.context(.focusTiming))
            XCTAssertNotNil(sample.context(.searchPress))
        }
    }

    func testOnlySearchFieldsCanBePressedAndOldTextRequiresAnEditableBridge() {
        for text in ["", "previous"] {
            let sample = Field()
            sample.value = text
            sample.subrole = nil
            XCTAssertNotNil(sample.context(.focusTiming))
            XCTAssertNil(sample.context(.searchPress))
            sample.subrole = "AXSecureTextField"
            XCTAssertNil(sample.context(.focusTiming))
            XCTAssertNil(sample.context(.searchPress))
            sample.subrole = "AXSearchField"
            sample.actions = nil
            XCTAssertNil(sample.context(.searchPress))
            XCTAssertNil(sample.context(.focusTiming))
            sample.actions = [kAXPressAction]
            XCTAssertEqual(sample.context(.searchPress) != nil, text.isEmpty)
            XCTAssertNil(sample.context(.focusTiming))
            sample.actions = [kAXPressAction, kAXCancelAction]
            for writable in [nil, false] {
                sample.rangeWritable = writable
                XCTAssertNil(sample.context(.focusTiming))
                XCTAssertEqual(sample.context(.searchPress) != nil, text.isEmpty)
            }
        }
    }

    func testFocusedPopoverCanReturnToTheSearchFieldOfItsOwnWindowOnly() throws {
        let window = application(1311), popover = application(1312), source = application(1313)
        let target = application(1314), field = application(1315), other = application(1316)
        let probe = NativeReceiverFocusProbe(root: application(1317), window: window, previous: source, field: field)
        var role = "AXPopover"
        var modal = false
        var parent: AXUIElement? = window
        var owner: AXUIElement? = window
        var targetParent = window
        var search = true
        var value = "Apple Park"
        func qualifies(_ purpose: NativeReceiverFocusProbe.Purpose) -> Bool {
            probe.textGroup(
                for: purpose,
                read: { node, key in
                    switch key {
                    case kAXRoleAttribute:
                        if CFEqual(node, popover) { return role as CFString }
                        if CFEqual(node, window) { return kAXWindowRole as CFString }
                        return (CFEqual(node, field) ? kAXTextFieldRole : kAXGroupRole) as CFString
                    case kAXSubroleAttribute:
                        if CFEqual(node, field) { return search ? "AXSearchField" as CFString : nil }
                        if CFEqual(node, source) || CFEqual(node, target) { return "iOSContentGroup" as CFString }
                    case kAXParentAttribute:
                        if CFEqual(node, field) { return target }
                        if CFEqual(node, source) { return popover }
                        if CFEqual(node, target) { return targetParent }
                        if CFEqual(node, popover) { return parent }
                    case kAXWindowAttribute: return CFEqual(node, source) ? owner : window
                    case kAXModalAttribute: return (CFEqual(node, popover) && modal) as NSNumber
                    case kAXEnabledAttribute, kAXFrontmostAttribute: return kCFBooleanTrue
                    case kAXValueAttribute: return value as CFString
                    case kAXSelectedTextAttribute: return "" as CFString
                    case kAXSelectedTextRangeAttribute:
                        var position = CFRange(location: value.utf16.count, length: 0)
                        return AXValueCreate(.cfRange, &position)
                    default: break
                    }
                    return nil
                }, actions: { _ in [kAXPressAction, kAXCancelAction] }, rangeWritable: { _ in true }) != nil
        }
        for purpose in [NativeReceiverFocusProbe.Purpose.focusTiming, .searchPress] {
            XCTAssertTrue(qualifies(purpose))
            for badRole in [kAXGroupRole, kAXSheetRole, kAXWindowRole, kAXMenuRole] {
                role = badRole
                XCTAssertFalse(qualifies(purpose))
            }
            role = "AXPopover"
            modal = true
            XCTAssertFalse(qualifies(purpose))
            modal = false
            for badLink in [nil, other] {
                parent = badLink
                XCTAssertFalse(qualifies(purpose))
                parent = window
                owner = badLink
                XCTAssertFalse(qualifies(purpose))
                owner = window
            }
            targetParent = other
            XCTAssertFalse(qualifies(purpose))
            targetParent = window
            search = false
            XCTAssertFalse(qualifies(purpose))
            search = true
            value = ""
            XCTAssertFalse(qualifies(purpose))
            value = "Apple Park"
        }
    }

    func testSameOperationCannotRepeatPressButCanContinueWithOtherPreparations() throws {
        for status in [AXError.success, .cannotComplete, .actionUnsupported] {
            let intent = try NativeIntent(["kind": "replace", "parameters": ["text": "x"]], mode: "write")
            let op = NativeOperation(
                timeoutMs: 3000, writable: true, intent: intent, target: [:], release: {}, cancelActive: {})
            defer { _ = op.finish() }
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var sends = 0
            func prepare() throws -> NativeSearchFieldPress.Result {
                try op.searchFieldPress.perform(
                    verify: { false }, eligible: { true }, onPreparation: receipt.recordPreparation,
                    invoke: { send in
                        send()
                        sends += 1
                        return status
                    })
            }
            XCTAssertEqual(try prepare(), status == .actionUnsupported ? .skipped : .observe)
            XCTAssertEqual(try prepare(), .skipped)
            XCTAssertEqual(sends, 1)
            XCTAssertTrue(receipt.preparation.first?.contains("AXPress") == true)
            BuildNativeFailureReceiptPass.run(
                NativePreparationUnavailable(description: "still waiting for receiver"), kind: "prepare_receiver",
                foreground: false, id: "editor", op: op, receipt: receipt)
            XCTAssertEqual(receipt.dispatch, "notDispatched")
            XCTAssertEqual(receipt.retryReason, "preparationUnavailable")
        }
    }

    func testLateFocusOrEligibilityLossDoesNotSendAPress() throws {
        let press = NativeSearchFieldPress()
        var checked = 0
        for ready in [true, false] {
            let result = try press.perform(
                verify: {
                    checked += 1
                    return ready
                },
                eligible: {
                    XCTAssertFalse(ready)
                    return false
                }, onPreparation: { _ in XCTFail("unexpected effect") },
                invoke: { _ in
                    XCTFail("no press")
                    return .success
                })
            XCTAssertEqual(result, ready ? .ready : .skipped)
        }
        XCTAssertEqual(checked, 2)
        XCTAssertFalse(press.attempted)
    }

    func testCancellationAndUnsentCallDoNotRecordPreparation() throws {
        let press = NativeSearchFieldPress()
        for cancel in [true, false] {
            do {
                let result = try press.perform(
                    verify: {
                        if cancel { throw CancellationError() }
                        return false
                    }, eligible: { true }, onPreparation: { _ in XCTFail("not sent") },
                    invoke: { _ in
                        XCTAssertFalse(cancel)
                        return .cannotComplete
                    })
                XCTAssertFalse(cancel)
                XCTAssertEqual(result, .skipped)
            } catch is CancellationError { XCTAssertTrue(cancel) }
            XCTAssertFalse(press.attempted)
        }
    }
}
