// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeToggleClickPolicyTests: XCTestCase {
    private let offer = NativeClickContract(
        routeFamily: "macos.axAction.AXPress", delivery: .objectAction, admission: .ready,
        reason: nil, preparationOptions: [])

    func testProvenTabButtonCanUseItsPressForAnOrdinaryClick() {
        let group = AXUIElementCreateApplication(901)
        let eligible = NativeToggleClickPolicy.actionOffer(
            offer, action: kAXPressAction, role: kAXRadioButtonRole, tabGroup: group, supportsFallback: true)
        XCTAssertEqual(eligible.admission, .ready)
        XCTAssertFalse(eligible.fallbackOnly)
        XCTAssertEqual(eligible.actionRequirement, .tabGroup(group))
        XCTAssertNotEqual(eligible.actionRequirement, .tabGroup(AXUIElementCreateApplication(902)))
    }

    func testOrdinaryRadioAndCheckboxKeepTheirDeclaredPressAvailableForClickFallback() {
        let radio = NativeToggleClickPolicy.actionOffer(
            offer, action: kAXPressAction, role: kAXRadioButtonRole, supportsFallback: true)
        XCTAssertEqual(radio.admission, .ready)
        XCTAssertTrue(radio.fallbackOnly)
        let checkbox = NativeToggleClickPolicy.actionOffer(
            offer, action: kAXPressAction, role: kAXCheckBoxRole, supportsFallback: true)
        XCTAssertEqual(checkbox.admission, .ready)
        XCTAssertTrue(checkbox.fallbackOnly)
    }

    func testPlainBackgroundToggleWithASeparateMenuDoesNotRequireMouseActivation() {
        func prefersPress(
            _ role: String, foreground: Bool = false, plain: Bool = true, enabled: Bool? = true,
            actions: [String] = [kAXPressAction, kAXShowMenuAction]
        ) -> Bool {
            NativeToggleClickPolicy.prefersBackgroundPress(
                .init(role: role, actions: actions.map { .init(name: $0, description: nil) },
                      enabled: enabled, applicationMenuContext: false, foreground: foreground),
                plainClick: plain)
        }
        for role in [kAXRadioButtonRole, kAXCheckBoxRole] {
            let preferred = prefersPress(role)
            XCTAssertTrue(preferred)
            let result = NativeToggleClickPolicy.actionOffer(
                offer, action: kAXPressAction, role: role, supportsFallback: true, backgroundToggle: preferred)
            XCTAssertEqual(result.admission, .ready)
            XCTAssertFalse(result.fallbackOnly)
            XCTAssertFalse(prefersPress(role, foreground: true))
            XCTAssertFalse(prefersPress(role, plain: false))
            XCTAssertFalse(prefersPress(role, enabled: nil))
            XCTAssertFalse(prefersPress(role, actions: [kAXPressAction]))
            XCTAssertFalse(prefersPress(role, actions: [kAXPressAction, kAXShowMenuAction, "AXOpen"]))
        }
        XCTAssertFalse(prefersPress(kAXMenuItemRole))
    }

    func testUnavailableAndUnrelatedPressOffersKeepTheirExistingAdmission() {
        let disabled = NativeClickContract(
            routeFamily: "macos.axAction.AXPress", delivery: .objectAction, admission: .unavailable,
            reason: "disabled", preparationOptions: [])
        XCTAssertEqual(NativeToggleClickPolicy.actionOffer(
            disabled, action: kAXPressAction, role: kAXCheckBoxRole, supportsFallback: true), disabled)
        XCTAssertEqual(NativeToggleClickPolicy.actionOffer(
            offer, action: kAXShowMenuAction, role: kAXCheckBoxRole, supportsFallback: true), offer)
        XCTAssertEqual(NativeToggleClickPolicy.actionOffer(
            offer, action: kAXPressAction, role: kAXButtonRole, supportsFallback: true), offer)
    }

    func testContractWithoutFallbackPriorityCannotAdvertiseThePressAsPrimary() {
        let checkbox = NativeToggleClickPolicy.actionOffer(
            offer, action: kAXPressAction, role: kAXCheckBoxRole, supportsFallback: false)
        XCTAssertEqual(checkbox.admission, .insufficientEvidence)
        XCTAssertFalse(checkbox.fallbackOnly)
    }

    func testGroupsTabMembershipAndNativeTabSubroleAreIndependentEvidence() {
        let tab = AXUIElementCreateApplication(901), other = AXUIElementCreateApplication(902)
        XCTAssertTrue(NativeToggleClickPolicy.containsTab(tab, tabs: [other, tab], subrole: nil, children: nil))
        XCTAssertFalse(NativeToggleClickPolicy.containsTab(tab, tabs: [other], subrole: "AXTabButton", children: [tab]))
        XCTAssertTrue(NativeToggleClickPolicy.containsTab(tab, tabs: nil, subrole: "AXTabButton", children: [tab]))
        XCTAssertFalse(NativeToggleClickPolicy.containsTab(tab, tabs: nil, subrole: nil, children: [tab]))
        XCTAssertFalse(NativeToggleClickPolicy.containsTab(tab, tabs: nil, subrole: "AXTabButton", children: [other]))
    }

    func testInactiveTabCanUseItsGroupsDeclaredSelectionIndependentlyOfItsActionCatalogue() throws {
        func accepts(
            role: String = kAXRadioButtonRole, actions: [String]? = [],
            selected: Bool? = false, enabled: Bool? = true, writable: Bool? = true
        ) -> Bool {
            let facts = NativeElementControl.ActionFacts(role: role, actions: actions?.map { .init(name: $0, description: nil) },
                                                        enabled: enabled, applicationMenuContext: false, foreground: false)
            return NativeTabSelection.accepts(facts, selected: selected, groupWritable: writable)
        }
        XCTAssertTrue(accepts())
        XCTAssertTrue(accepts(actions: [kAXShowMenuAction]))
        XCTAssertFalse(accepts(role: kAXCheckBoxRole))
        XCTAssertTrue(accepts(actions: [kAXPressAction]))
        XCTAssertTrue(accepts(actions: nil))
        XCTAssertFalse(accepts(selected: true))
        XCTAssertFalse(accepts(enabled: false))
        XCTAssertFalse(accepts(writable: nil))

        func permits(_ kind: String = "click", _ parameters: [String: Any] = [:]) throws -> Bool {
            try NativeTabSelection.permits(NativeIntent(["kind": kind, "parameters": parameters], mode: "write"))
        }
        XCTAssertTrue(try permits("click", ["button": "left", "count": 1]))
        XCTAssertFalse(try permits("click", ["button": "right"]))
        XCTAssertFalse(try permits("click", ["count": 2]))
        XCTAssertFalse(try permits("click", ["x": 10, "y": 20]))
        XCTAssertFalse(try permits("action", ["action": kAXPressAction]))
    }
}
