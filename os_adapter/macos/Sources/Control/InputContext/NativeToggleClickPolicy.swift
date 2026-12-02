// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import ApplicationServices

/// Tab buttons select their page through AXPress. A generic check or radio
/// can instead expose a state-only toggle, insufficient for an ordinary click.
enum NativeToggleClickPolicy {
    static func containsTab(
        _ tab: AXUIElement, tabs: [AXUIElement]?, subrole: @autoclosure () -> String?,
        children: @autoclosure () -> [AXUIElement]?
    ) -> Bool {
        if let tabs { return tabs.contains { CFEqual($0, tab) } }
        return subrole() == "AXTabButton" && children()?.contains { CFEqual($0, tab) } == true
    }

    @MainActor static func tabGroup(of element: AXUIElement, role: String?) -> AXUIElement? {
        guard role == kAXRadioButtonRole,
            let group = AXAccess.element(element, kAXParentAttribute),
            AXAccess.read(group, kAXRoleAttribute).value as? String == kAXTabGroupRole,
            AXAccess.enabled(group) != false,
            containsTab(element, tabs: AXAccess.read(group, kAXTabsAttribute).value as? [AXUIElement],
                        subrole: AXAccess.read(element, kAXSubroleAttribute).value as? String,
                        children: AXAccess.read(group, kAXChildrenAttribute).value as? [AXUIElement])
        else { return nil }
        return group
    }

    static func actionOffer(
        _ original: NativeClickContract, action: String, role: String?, tabGroup: AXUIElement? = nil
    ) -> NativeClickContract {
        guard action == kAXPressAction, [kAXCheckBoxRole, kAXRadioButtonRole].contains(role ?? ""),
            original.delivery == .objectAction,
            [.ready, .preparationRequired].contains(original.admission)
        else { return original }
        if role == kAXRadioButtonRole, let tabGroup {
            var supported = original
            supported.actionRequirement = .tabGroup(tabGroup)
            return supported
        }
        return .init(
            routeFamily: original.routeFamily, delivery: original.delivery, admission: .insufficientEvidence,
            reason: "Full click activation through AXPress is unconfirmed for this check or radio control; mouse routes remain independent.",
            preparationOptions: [])
    }
}
