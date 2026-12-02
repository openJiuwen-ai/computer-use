// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// A passive caption or cell can share its native table row's selection press.
/// A button, switch or editor in the same cell owns its own first-click behavior.
@MainActor enum NativeRowClickReceiver {
    static func ownsPress(_ actions: [String]) -> Bool {
        actions.contains(kAXPressAction) || actions.contains("AXPick")
    }

    static func ownsPress(_ node: AXUIElement) -> Bool {
        var raw: CFArray?
        guard AXUIElementCopyActionNames(node, &raw) == .success, let actions = raw as? [String] else { return false }
        return ownsPress(actions)
    }

    static func row(
        for hit: AXUIElement, in window: AXUIElement, pid: pid_t,
        role: @MainActor (AXUIElement) -> String? = { AXAccess.read($0, kAXRoleAttribute).value as? String },
        parent: @MainActor (AXUIElement) -> AXUIElement? = { AXAccess.element($0, kAXParentAttribute) },
        selected: @MainActor (AXUIElement) -> Bool? = { AXAccess.read($0, kAXSelectedAttribute).value as? Bool },
        owner: @MainActor (AXUIElement) -> AXUIElement? = { AXAccess.element($0, kAXWindowAttribute) },
        process: @MainActor (AXUIElement) -> pid_t? = BackgroundEvents.accessibilityProcessID,
        ownsPress: @MainActor (AXUIElement) -> Bool = NativeRowClickReceiver.ownsPress
    ) -> AXUIElement? {
        guard case .row(let row) = receiver(of: hit, role: role, parent: parent, ownsPress: ownsPress), let container = parent(row),
            [kAXTableRole, kAXOutlineRole].contains(role(container)), selected(row) != nil,
            process(row) == pid, let owningWindow = owner(row), CFEqual(owningWindow, window) else { return nil }
        return row
    }

    /// Selection in the host and peer-row exclusion in a content service use
    /// the same passive ancestry. An editor or button ends that ancestry.
    enum Receiver { case row(AXUIElement), separateControl, unknown }

    static func receiver(
        of hit: AXUIElement, role: (AXUIElement) throws -> String?, parent: (AXUIElement) throws -> AXUIElement?,
        ownsPress: (AXUIElement) throws -> Bool
    ) rethrows -> Receiver {
        var current = hit
        for _ in 0..<4 {
            switch try role(current) {
            case kAXStaticTextRole, kAXCellRole:
                if try ownsPress(current) { return .separateControl }
                guard let next = try parent(current) else { return .unknown }
                current = next
            case kAXRowRole: return .row(current)
            default: return .unknown
            }
        }
        return .unknown
    }
}
