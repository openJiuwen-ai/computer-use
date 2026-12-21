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
        var protectedContent = false
        var valueReads = 0
        var selection = CFRange()
        var subrole: String? = "AXSearchField"
        var actions: [String]? = [kAXPressAction, kAXCancelAction]
        var rangeWritable: Bool? = true

        init() { fieldParent = group }

        func context(previous: AXUIElement? = nil) -> NativeReceiverFocusProbe.SearchContext? {
            let probe = NativeReceiverFocusProbe(root: root, window: window, previous: previous ?? group, field: field)
            return probe.searchContext(
                read: { node, key in
                    switch key {
                    case kAXRoleAttribute: return (node == field ? kAXTextFieldRole : previousRole) as CFString
                    case kAXSubroleAttribute:
                        if node == field { return subrole as CFString? }
                        if node == group || node == other { return "iOSContentGroup" as CFString }
                    case kAXParentAttribute: return node == field ? fieldParent : group
                    case "AXProtectedContent": return protectedContent as NSNumber
                    case kAXValueAttribute:
                        valueReads += 1
                        return value as CFString?
                    case kAXNumberOfCharactersAttribute: return value?.utf16.count as NSNumber?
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
        XCTAssertEqual(sample.context()?.group, sample.group)
        XCTAssertEqual(sample.context(previous: sample.nested)?.group, sample.group)
        XCTAssertNil(sample.context(previous: sample.other))
        for parent in [nil, sample.field, sample.window, sample.other] {
            sample.fieldParent = parent
            XCTAssertNil(sample.context())
        }
        sample.fieldParent = sample.group
        for flag in [nil, false] {
            sample.enabled = flag
            XCTAssertNil(sample.context())
            sample.enabled = true
            sample.active = flag
            XCTAssertNil(sample.context())
            sample.active = true
        }
        sample.previousRole = kAXTextFieldRole
        XCTAssertNil(sample.context())
        sample.previousRole = kAXGroupRole
        sample.value = nil
        XCTAssertNil(sample.context())
    }

    func testOnlyTheOriginalSearchActionAndSelectionCanBeReused() throws {
        let sample = Field()
        sample.value = "🌉 San Francisco"
        let first = try XCTUnwrap(sample.context(previous: sample.nested))
        XCTAssertEqual(sample.context(), first)
        XCTAssertNil(sample.context(previous: sample.other))
        sample.selection = CFRange(location: 2, length: 0)
        XCTAssertNotEqual(try XCTUnwrap(sample.context()), first)
        sample.selection = CFRange()
        sample.value = "地铁北京站"
        XCTAssertNotEqual(try XCTUnwrap(sample.context()), first)
        // A missing range cannot by itself disqualify the search action.
        for position in [-1, Int.max] {
            sample.selection = CFRange(location: position, length: 0)
            XCTAssertNotNil(sample.context())
        }
    }

    func testOnlySearchFieldsCanBePressedAndOldTextRequiresAnEditableBridge() {
        for text in ["", "previous"] {
            let sample = Field()
            sample.value = text
            sample.subrole = nil
            XCTAssertNil(sample.context())
            sample.subrole = "AXSecureTextField"
            XCTAssertNil(sample.context())
            sample.subrole = "AXSearchField"
            sample.actions = nil
            XCTAssertNil(sample.context())
            XCTAssertEqual(sample.valueReads, 0)
            sample.actions = [kAXPressAction]
            sample.protectedContent = true
            XCTAssertNil(sample.context())
            XCTAssertEqual(sample.valueReads, 0)
            sample.protectedContent = false
            XCTAssertEqual(sample.context() != nil, text.isEmpty)
            sample.actions = [kAXPressAction, kAXCancelAction]
            for writable in [nil, false] {
                sample.rangeWritable = writable
                XCTAssertEqual(sample.context() != nil, text.isEmpty)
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
        func qualifies() -> Bool {
            probe.searchContext(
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
                    case kAXSelectedTextRangeAttribute:
                        var position = CFRange(location: value.utf16.count, length: 0)
                        return AXValueCreate(.cfRange, &position)
                    default: break
                    }
                    return nil
                }, actions: { _ in [kAXPressAction, kAXCancelAction] }, rangeWritable: { _ in true }) != nil
        }
        XCTAssertTrue(qualifies())
        for badRole in [kAXGroupRole, kAXSheetRole, kAXWindowRole, kAXMenuRole] {
            role = badRole
            XCTAssertFalse(qualifies())
        }
        role = "AXPopover"
        modal = true
        XCTAssertFalse(qualifies())
        modal = false
        for badLink in [nil, other] {
            parent = badLink
            XCTAssertFalse(qualifies())
            parent = window
            owner = badLink
            XCTAssertFalse(qualifies())
            owner = window
        }
        targetParent = other
        XCTAssertFalse(qualifies())
        targetParent = window
        search = false
        XCTAssertFalse(qualifies())
        search = true
        value = ""
        XCTAssertFalse(qualifies())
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
