// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

/// AXWindow can point to the presenting document. Keep its identity separate
/// from the observed sheet or popover that contains the original control.
struct NativeForegroundAttachment<Node> {
    let document: UInt32
    let physicalID: UInt32
    let surface: Node
    let element: Node
    let ancestors: [Node]

    func keyboardExposure<Process>(
        focused: Node, id: UInt32?, facts: NativePopupFacts<Node, Process>, same: (Node, Node) -> Bool
    ) throws -> NativeGlobalClickTarget.Exposure {
        let physical = NativeGlobalClickTarget.Exposure(window: physicalID, hit: id)
        guard physical == .target else { return physical }
        guard same(focused, surface), try attached(facts: facts, same: same) else { return .otherControl }
        return .target
    }

    func exposure<Process>(
        windowHit: UInt32?, pointHit: Node?, facts: NativePopupFacts<Node, Process>,
        same: (Node, Node) -> Bool, owned: (UInt32) -> Bool
    ) throws -> NativeGlobalClickTarget.Exposure {
        let physical = NativeGlobalClickTarget.Exposure(window: physicalID, hit: windowHit)
        guard physical == .target else { return physical }
        guard owned(physicalID) else { return .otherControl }
        if try !attached(facts: facts, same: same) {
            guard let pointHit, same(pointHit, element), try trackingMenu(facts: facts, same: same)
            else { return .otherControl }
            return .target
        }
        let hit = try NativeGlobalClickTarget.receiver(
            pointHit, target: element, same: same, role: facts.role, parent: facts.parent)
        return hit == .target ? .target : .otherControl
    }

    // AppKit can keep the presenting window's ID on both AXMenu and
    // AXMenuItem while a separate tracking window receives the actual click.
    // Require the exact AX hit and both directions of the menu-item edge.
    private func trackingMenu<Process>(
        facts: NativePopupFacts<Node, Process>, same: (Node, Node) -> Bool
    ) throws -> Bool {
        guard physicalID != document, try facts.role(element) == "AXMenuItem",
            let menu = ancestors.last, try facts.role(menu) == "AXMenu",
            let parent = try facts.parent(element), same(parent, menu),
            try facts.nativePopup(physicalID), let owner = try facts.windowID(surface),
            let role = try facts.role(surface),
            role == "AXPopover" || role == "AXSheet" || (role == "AXWindow" && owner == document)
        else { return false }
        for node in [menu, element] {
            if let id = try facts.windowID(node), ![document, owner, physicalID].contains(id) { return false }
        }
        return try LocalMenuAttachment.confirms(
            leaf: element, ancestors: ancestors, window: surface, requireKnownRoles: true,
            same: same, role: facts.role, children: { try facts.children($0) ?? [] })
    }

    private func attached<Process>(
        facts: NativePopupFacts<Node, Process>, same: (Node, Node) -> Bool
    ) throws -> Bool {
        guard physicalID != document,
            let start = ancestors.lastIndex(where: { same($0, surface) }),
            let role = try facts.role(surface), role == "AXPopover" || role == "AXSheet",
            try facts.windowID(surface) == physicalID,
            try ObservedPath.matches(Array(ancestors[start...]) + [element], root: surface, same: same,
                children: { try facts.children($0) ?? [] })
        else { return false }
        // Some providers report the document's native ID on descendants.
        // A different third window is positive evidence of a changed target.
        if let id = try facts.windowID(element), id != document && id != physicalID { return false }
        return true
    }
}
