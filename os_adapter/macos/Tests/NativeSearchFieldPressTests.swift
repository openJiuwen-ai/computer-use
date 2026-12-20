// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeSearchFieldPressTests: XCTestCase {
    private func application(_ pid: pid_t) -> AXUIElement { AXUIElementCreateApplication(pid) }

    func testOnlyAnEmptySearchFieldSharingTheFocusedContentGroupQualifies() throws {
        let root = application(1301)
        let window = application(1302)
        let group = application(1303)
        let nested = application(1304)
        let field = application(1305)
        let other = application(1306)
        var fieldParent: AXUIElement? = group
        var oldRole = kAXGroupRole
        var enabled: Bool? = true
        var active: Bool? = true
        var value: String? = ""
        var subrole: String? = "AXSearchField"
        var actions: [String]? = [kAXPressAction, kAXCancelAction]
        var rangeWritable: Bool? = true

        func matches(_ previous: AXUIElement, _ purpose: NativeReceiverFocusProbe.Purpose = .searchPress) -> Bool {
            let probe = NativeReceiverFocusProbe(root: root, window: window, previous: previous, field: field)
            let result = probe.textGroup(
                for: purpose,
                read: { node, key in
                    switch key {
                    case kAXRoleAttribute: return (CFEqual(node, field) ? kAXTextFieldRole : oldRole) as CFString
                    case kAXSubroleAttribute:
                        if CFEqual(node, field) { return subrole as CFString? }
                        if CFEqual(node, group) || CFEqual(node, other) { return "iOSContentGroup" as CFString }
                    case kAXParentAttribute: return CFEqual(node, field) ? fieldParent : group
                    case kAXValueAttribute: return value as CFString?
                    case kAXEnabledAttribute: return enabled as NSNumber?
                    case kAXFrontmostAttribute: return active as NSNumber?
                    default: break
                    }
                    return nil
                }, actions: { _ in actions }, rangeWritable: { _ in rangeWritable })
            return result.map { CFEqual($0, group) } == true
        }

        XCTAssertTrue(matches(group))
        XCTAssertTrue(matches(nested))
        XCTAssertTrue(matches(nested, .focusTiming))
        XCTAssertFalse(matches(other))
        XCTAssertFalse(matches(other, .focusTiming))
        for parent in [nil, field, window, other] {
            fieldParent = parent
            XCTAssertFalse(matches(nested))
        }
        fieldParent = group
        for flag in [nil, false] {
            enabled = flag
            XCTAssertFalse(matches(group))
            enabled = true
            active = flag
            XCTAssertFalse(matches(nested))
            active = true
        }
        for text in [nil, "existing query"] {
            value = text
            XCTAssertFalse(matches(group))
        }
        value = ""
        oldRole = kAXTextFieldRole
        XCTAssertFalse(matches(nested))
        oldRole = kAXGroupRole
        actions = nil
        XCTAssertFalse(matches(nested))
        XCTAssertFalse(matches(nested, .focusTiming))
        actions = [kAXPressAction]
        XCTAssertTrue(matches(nested))
        XCTAssertFalse(matches(nested, .focusTiming))
        actions = [kAXPressAction, kAXCancelAction]
        for writable in [nil, false] {
            rangeWritable = writable
            XCTAssertFalse(matches(nested, .focusTiming))
            XCTAssertTrue(matches(nested))
        }
        rangeWritable = true
        subrole = nil
        XCTAssertTrue(matches(nested, .focusTiming))
        XCTAssertFalse(matches(nested))
        subrole = "AXSecureTextField"
        XCTAssertFalse(matches(group))
        XCTAssertFalse(matches(group, .focusTiming))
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
