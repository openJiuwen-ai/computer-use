// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// A pressable leaf directly listed by its owner has a concrete mouse
/// destination when the window's hit test identifies that same leaf.
enum NativeDirectListClick {
    static func pressableLeaf(actions: [String]?, hasNoChildren: Bool) -> Bool {
        hasNoChildren && actions == [kAXPressAction]
    }

    static func directItem(
        role: String?, parentRole: String?, actions: [String]?,
        hasNoChildren: Bool, listedOnce: Bool
    ) -> Bool {
        role == kAXStaticTextRole && parentRole == kAXListRole
            && pressableLeaf(actions: actions, hasNoChildren: hasNoChildren) && listedOnce
    }

    @MainActor static func prefersPointer(
        _ element: AXUIElement, role: String?, actions: [String]?, pid: pid_t
    ) throws -> Bool {
        guard role == kAXStaticTextRole, actions == [kAXPressAction],
            let parent = AXAccess.element(element, kAXParentAttribute),
            AXAccess.read(parent, kAXRoleAttribute).value as? String == kAXListRole,
            BackgroundEvents.accessibilityProcessID(element) == pid,
            BackgroundEvents.accessibilityProcessID(parent) == pid
        else { return false }
        try RequestDiagnostics.checkCancellation()
        let item = directItem(
            role: role, parentRole: kAXListRole,
            actions: actions, hasNoChildren: AXAccess.elements(element, kAXChildrenAttribute, limit: 1)?.isEmpty == true,
            listedOnce: AXAccess.elements(parent, kAXChildrenAttribute, limit: 2048)?.filter { CFEqual($0, element) }.count == 1)
        try RequestDiagnostics.checkCancellation()
        return item
    }
}
