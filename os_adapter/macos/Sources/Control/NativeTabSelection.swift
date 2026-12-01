// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Replace the original tab group's singleton selection with its addressed tab.
@MainActor enum NativeTabSelection {
    struct Contract: Equatable {
        let group: AXUIElement
        let windowID: CGWindowID

        static func == (lhs: Self, rhs: Self) -> Bool {
            lhs.windowID == rhs.windowID && CFEqual(lhs.group, rhs.group)
        }
    }

    nonisolated static func permits(_ intent: NativeIntent) -> Bool {
        intent.isPlainAddressedClick && !intent.windowCloseControl
    }

    nonisolated static func accepts(
        role: String?, subrole: String?, actions: [String]?, selected: Bool?, enabled: Bool?, groupWritable: Bool?
    ) -> Bool {
        NativeToggleClickPolicy.isTabButton(role: role, subrole: subrole) && actions?.isEmpty == true
            && selected == false && enabled == true && groupWritable == true
    }

    static func sample(
        _ tab: AXUIElement, role: String?, actions: [String]?, enabled: Bool?, in fixed: NativeFixedInputWindow
    ) -> Contract? {
        guard let group = NativeToggleClickPolicy.tabGroup(of: tab, role: role),
            accepts(
                role: role, subrole: AXAccess.read(tab, kAXSubroleAttribute).value as? String, actions: actions,
                selected: AXAccess.read(tab, kAXSelectedAttribute).value as? Bool, enabled: enabled,
                groupWritable: AXAccess.writable(group, kAXSelectedChildrenAttribute).value),
            let windowID = BackgroundEvents.nativeWindowID(fixed.window),
            let tabs = AXAccess.read(group, kAXTabsAttribute).value as? [AXUIElement], tabs.count <= 128,
            tabs.filter({ CFEqual($0, tab) }).count == 1,
            let previous = soleSelection(in: group), !CFEqual(previous, tab),
            tabs.filter({ CFEqual($0, previous) }).count == 1,
            NativeToggleClickPolicy.isTabButton(
                role: AXAccess.read(previous, kAXRoleAttribute).value as? String,
                subrole: AXAccess.read(previous, kAXSubroleAttribute).value as? String),
            AXAccess.read(previous, kAXSelectedAttribute).value as? Bool == true,
            let previousGroup = AXAccess.element(previous, kAXParentAttribute), CFEqual(previousGroup, group),
            [tab, group, previous].allSatisfy({ element in
                var pid: pid_t = 0
                return AXUIElementGetPid(element, &pid) == .success && pid == fixed.application.processIdentifier
                    && BackgroundEvents.accessibilityProcessID(element) == pid
                    && BackgroundEvents.nativeWindowID(element) == windowID
            })
        else { return nil }
        return Contract(group: group, windowID: windowID)
    }

    static func execute(
        _ tab: AXUIElement, contract: Contract, check: @MainActor () throws -> Void,
        onDispatch: @MainActor () throws -> Void, onReturned: @MainActor () -> Void
    ) throws -> NativeElementControl.ActionResult {
        var dispatched = false
        let status = try AXMessaging.setAttributeValue(
            contract.group, kAXSelectedChildrenAttribute as CFString, [tab] as CFArray, window: contract.windowID
        ) {
            try RequestDiagnostics.checkCancellation()
            try check()
            try onDispatch()
            dispatched = true
        }
        guard dispatched else {
            throw NativeRouteUnavailable(description: "the original tab group's AX write is unavailable")
        }
        onReturned()
        guard status == .success else {
            throw DriverError(
                "native tab selection returned AX error \(status.rawValue); effect unknown, not retried",
                code: .executionUnknown, effect: .possible)
        }
        do {
            try RequestDiagnostics.checkCancellation()
            try check()
            if let selected = soleSelection(in: contract.group), CFEqual(selected, tab),
                AXAccess.read(tab, kAXSelectedAttribute).value as? Bool == true
            {
                return .init(verified: true, detail: "Original tab is the sole selected tab; active content remains unconfirmed.")
            }
        } catch {}
        return .init(
            verified: false,
            detail: "Original tab selection dispatched; resulting selection and active content are unconfirmed.")
    }

    private static func soleSelection(in group: AXUIElement) -> AXUIElement? {
        guard let children = AXAccess.read(group, kAXSelectedChildrenAttribute).value as? [AXUIElement], children.count == 1
        else { return nil }
        return children[0]
    }
}
