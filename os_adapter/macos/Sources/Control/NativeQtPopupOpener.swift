// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

/// Positive Qt menu-opener semantics, not a general AX action prerequisite.
/// Qt creates its native popup according to the process-local activity state;
/// an AXPress declaration by itself establishes neither that state nor this need.
struct NativeQtPopupOpener: Equatable {
    static let roles: Set<String> = [kAXMenuButtonRole, kAXPopUpButtonRole, kAXComboBoxRole]
    let list: AXUIElement

    static func == (lhs: Self, rhs: Self) -> Bool { CFEqual(lhs.list, rhs.list) }

    /// Some combos publish their actual item view in the document even while
    /// closed. Only prepare that original opener; a native AppKit button in a
    /// Qt-hosting process can expose AXShowMenu without this list relationship.
    static func ownedList<Node>(
        opener: Node, children: [Node]?, role: (Node) -> String?, parent: (Node) -> Node?,
        same: (Node, Node) -> Bool
    ) -> Node? {
        guard let children else { return nil }
        let lists = children.filter { role($0) == kAXListRole && parent($0).map { same($0, opener) } == true }
        return lists.count == 1 ? lists[0] : nil
    }

    @MainActor static func query(
        opener: AXUIElement, role: String?, actions: [NativeAction.Item]?, process: pid_t
    ) -> Self? {
        guard let role, roles.contains(role),
            actions?.contains(where: { $0.name == kAXShowMenuAction }) == true,
            let list = ownedList(opener: opener, children: AXAccess.elements(opener, kAXChildrenAttribute, limit: 64),
                role: { AXAccess.read($0, kAXRoleAttribute).value as? String },
                parent: { AXAccess.element($0, kAXParentAttribute) }, same: { CFEqual($0, $1) }),
            let receiver = NativeProcessIdentity.read(process), NativeMappedInputProvider.qtCocoa.isLoaded(in: receiver)
        else { return nil }
        return .init(list: list)
    }

    func applies(action: String) -> Bool { action == kAXPressAction || action == kAXShowMenuAction }

    static func requirePrepared(_ outcome: NativeApplicationContextUnit.Outcome) throws {
        // Unknown initial activity does not prove an inactive receiver. But a
        // positive inactive observation followed only by "posted" is not ready.
        guard outcome == .activityObserved || outcome == .skipped else {
            throw NativePreparationUnavailable(
                description: "the Qt popup opener remains locally inactive; requested action was not sent")
        }
    }
}
