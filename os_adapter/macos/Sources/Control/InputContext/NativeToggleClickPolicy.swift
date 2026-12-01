// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import ApplicationServices

/// Tab buttons select their page through AXPress. A generic check or radio
/// can instead expose a state-only toggle, insufficient for an ordinary click.
enum NativeToggleClickPolicy {
    nonisolated static func isTabButton(role: String?, subrole: String?) -> Bool {
        role == kAXRadioButtonRole && subrole == "AXTabButton"
    }

    @MainActor static func tabGroup(of element: AXUIElement, role: String?) -> AXUIElement? {
        guard role == kAXRadioButtonRole,
            isTabButton(role: role, subrole: AXAccess.read(element, kAXSubroleAttribute).value as? String),
            let group = AXAccess.element(element, kAXParentAttribute),
            AXAccess.read(group, kAXRoleAttribute).value as? String == kAXTabGroupRole,
            AXAccess.enabled(group) == true,
            AXAccess.elements(group, kAXChildrenAttribute, limit: 128)?.contains(where: { CFEqual($0, element) }) == true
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
