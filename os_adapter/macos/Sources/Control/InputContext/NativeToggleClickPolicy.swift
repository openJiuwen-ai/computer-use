// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import ApplicationServices

/// Tab buttons select their page through AXPress. Other check and radio
/// controls can expose their primary action without a usable mouse target.
/// Keep the mouse route first for controls with additional click semantics.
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

    /// A covered control can consume the first mouse down as key-window
    /// selection. A primary Press and a separate context menu distinguish
    /// ordinary toggles from controls whose mouse surface has another job.
    @MainActor static func prefersBackgroundPress(
        _ facts: NativeElementControl.ActionFacts, plainClick: Bool
    ) -> Bool {
        guard plainClick, !facts.foreground, facts.enabled == true,
            !facts.applicationMenuContext, facts.popupContext == nil, facts.qtComboChoice == nil,
            [kAXRadioButtonRole, kAXCheckBoxRole].contains(facts.role ?? ""),
            facts.ordinaryClickAction == kAXPressAction, let actions = facts.actions else { return false }
        return actions.contains { $0.name == kAXShowMenuAction }
            && actions.allSatisfy { [kAXPressAction, kAXShowMenuAction, "AXScrollToVisible", kAXRaiseAction].contains($0.name) }
    }

    static func actionOffer(
        _ original: NativeClickContract, action: String, role: String?, tabGroup: AXUIElement? = nil,
        supportsFallback: Bool, backgroundToggle: Bool = false
    ) -> NativeClickContract {
        guard action == kAXPressAction, [kAXCheckBoxRole, kAXRadioButtonRole].contains(role ?? ""),
            original.delivery == .objectAction,
            [.ready, .preparationRequired].contains(original.admission)
        else { return original }
        var supported = original
        if role == kAXRadioButtonRole, let tabGroup {
            supported.actionRequirement = .tabGroup(tabGroup)
        } else if !backgroundToggle {
            guard supportsFallback else {
                return .init(
                    routeFamily: original.routeFamily, delivery: original.delivery, admission: .insufficientEvidence,
                    reason: "This click contract cannot rank AXPress as a fallback for the control.",
                    preparationOptions: [])
            }
            supported.fallbackOnly = true
        }
        return supported
    }
}
