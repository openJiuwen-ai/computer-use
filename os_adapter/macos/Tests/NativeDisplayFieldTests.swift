// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeDisplayFieldTests: XCTestCase {
    private func sample(
        role: String = kAXTextFieldRole, declaresPress: Bool = true, editable: Bool? = nil,
        writableProperty: String? = nil, failedQuery: String? = nil,
        ownerEnabled: Bool? = true, containerEnabled: Bool = true, ownerIsWindow: Bool = false, webDocument: Bool = false,
        wrongWindow: Bool = false, detached: Bool = false
    ) throws -> Bool {
        let field = AXUIElementCreateApplication(10), owner = AXUIElementCreateApplication(11)
        let container = AXUIElementCreateApplication(12), window = AXUIElementCreateApplication(13)
        return try NativeDisplayField.sample(field, role: role, enabled: false, declaredPress: declaresPress) { node, key in
            switch key {
            case "AXEditable" where CFEqual(node, field):
                return editable.map { .value(NSNumber(value: $0)) } ?? .unsupported
            case kAXParentAttribute:
                if CFEqual(node, field) { return .value(ownerIsWindow ? window : owner) }
                if CFEqual(node, owner) { return .value(container) }
                if CFEqual(node, container) && !detached { return .value(window) }
            case kAXWindowAttribute where CFEqual(node, field):
                return .value(wrongWindow ? AXUIElementCreateApplication(14) : window)
            case kAXEnabledAttribute:
                if CFEqual(node, owner) { return ownerEnabled.map { .value(NSNumber(value: $0)) } ?? .unsupported }
                return .value(NSNumber(value: !CFEqual(node, container) || containerEnabled))
            case kAXRoleAttribute:
                if webDocument && CFEqual(node, container) { return .value("AXWebArea" as CFString) }
                return .value((CFEqual(node, window) ? kAXWindowRole : kAXListRole) as CFString)
            case kAXFocusedAttribute, kAXPlaceholderValueAttribute:
                XCTFail("Display presentation was read to authorize a press")
            default: break
            }
            return .unsupported
        } writable: { node, key in
            XCTAssertEqual(node, field)
            return key == failedQuery ? .unavailable(.cannotComplete) : .value(key == writableProperty)
        }
    }

    func testOwnedActivationDoesNotDependOnPlaceholderFocusOrOwnerRole() throws {
        XCTAssertTrue(try sample())
        XCTAssertFalse(try sample(ownerEnabled: nil))
        XCTAssertFalse(try sample(ownerEnabled: false))
        XCTAssertFalse(try sample(containerEnabled: false))
        XCTAssertFalse(try sample(ownerIsWindow: true))
        XCTAssertFalse(try sample(wrongWindow: true))
        XCTAssertFalse(try sample(detached: true))
    }

    func testDisabledEditorAndControlsDoNotInheritDisplayPress() throws {
        XCTAssertFalse(try sample(role: kAXButtonRole))
        XCTAssertFalse(try sample(declaresPress: false))
        XCTAssertFalse(try sample(editable: true))
        XCTAssertFalse(try sample(webDocument: true))
        XCTAssertTrue(try sample(editable: false, writableProperty: kAXFocusedAttribute))
        for key in [kAXFocusedAttribute, kAXValueAttribute, kAXSelectedTextAttribute] {
            XCTAssertFalse(try sample(writableProperty: key))
            XCTAssertFalse(try sample(failedQuery: key))
        }
    }

    func testEnabledRepresentationMatchesAtDispatchWithoutBroadCoercion() throws {
        let variants: [(Any, Any)] = [(true, NSNumber(value: Int32(1))), (false, NSNumber(value: Int32(0)))]
        for (boolean, numeric) in variants {
            let batch = try NativeSelectionBasis.scalar(property: "AXEnabled", value: numeric, status: nil)
            let single = try NativeSelectionBasis.scalar(property: "AXEnabled", value: boolean, status: nil)
            try NativeSelectionBasis.compare(batch, single)
            try NativeSelectionBasis.compare(single, batch)
            XCTAssertNotEqual(
                try NativeSelectionBasis.scalar(property: "AXEditable", value: numeric, status: nil),
                try NativeSelectionBasis.scalar(property: "AXEditable", value: boolean, status: nil))
        }
        let disabled = try NativeSelectionBasis.scalar(property: "AXEnabled", value: false, status: nil)
        let enabled = try NativeSelectionBasis.scalar(property: "AXEnabled", value: true, status: nil)
        XCTAssertThrowsError(try NativeSelectionBasis.compare(disabled, enabled))
        XCTAssertNil(AXAccess.enabledValue(NSNumber(value: Int32(2))))
        XCTAssertNil(AXAccess.enabledValue("1" as CFString))
        let absent = try NativeSelectionBasis.scalar(property: "AXEnabled", value: nil, status: ["state": "absent"])
        XCTAssertThrowsError(try NativeSelectionBasis.compare(disabled, absent))
    }

    func testDisplayFieldOnlyAuthorizesItsDeclaredPress() throws {
        let press = NativeAction.Item(name: kAXPressAction, description: nil)
        var facts = NativeElementControl.ActionFacts(
            role: kAXTextFieldRole, actions: [press], enabled: false, applicationMenuContext: false, foreground: false)
        XCTAssertFalse(facts.permitsAction(kAXPressAction))
        facts.displayFieldPress = try sample()
        XCTAssertEqual(facts.enabled, false)
        XCTAssertTrue(facts.permitsAction(kAXPressAction))
        XCTAssertFalse(facts.permitsAction(kAXConfirmAction))
        XCTAssertTrue(facts.permitsDisplayFieldClick(kAXPressAction))
        let activeEditor = NativeElementControl.ActionFacts(
            role: kAXTextFieldRole, actions: [press], enabled: true, applicationMenuContext: false, foreground: false)
        XCTAssertTrue(activeEditor.permitsAction(kAXPressAction))
        XCTAssertFalse(activeEditor.permitsDisplayFieldClick(kAXPressAction))
    }

    func testDisplayFieldPointerRequiresTheOriginalExactHit() {
        XCTAssertTrue(NativeElementPointerUnit.allowsDispatchBasis(
            .exactHit, requirement: .contentReceiver, exactOriginalHit: true, hasMember: false,
            hitRequirement: .exactElement))
        XCTAssertFalse(NativeElementPointerUnit.allowsDispatchBasis(
            .ownedControlPart, requirement: .contentReceiver, exactOriginalHit: false, hasMember: false,
            hitRequirement: .exactElement))
        XCTAssertFalse(NativeElementPointerUnit.allowsDispatchBasis(
            .exactHit, requirement: .contentReceiver, exactOriginalHit: false, hasMember: true,
            hitRequirement: .exactElement))
    }
}
