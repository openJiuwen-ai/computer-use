// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

/// The opener and its separate popup may publish the same list. Retain both
/// paths for this click only; the popup never becomes the document binding.
struct NativeForegroundListChoice<Node, Process: Equatable> {
    let process: Process
    let owner: Node
    let ownerID: UInt32
    let ancestors: [Node]
    let element: Node
    let popup: Node
    let popupID: UInt32

    static func isItem(_ role: String?) -> Bool {
        switch role {
        case "AXStaticText", "AXRow", "AXCell", "AXListItem", "AXButton", "AXRadioButton", "AXCheckBox": true
        default: false
        }
    }

    /// AXWindow on the item can be the popup even when the caller received
    /// the item under a document's opener. Only the retained observation
    /// path can supply that document. Both paths are checked at delivery.
    static func observedOwner(
        window: Node, id: UInt32, ancestors: [Node],
        facts: NativePopupFacts<Node, Process>, same: (Node, Node) -> Bool
    ) throws -> (window: Node, id: UInt32) {
        guard !ancestors.contains(where: { same($0, window) }),
            let observed = try ancestors.last(where: { try facts.role($0) == "AXWindow" }),
            let observedID = try facts.windowID(observed)
        else { return (window, id) }
        return (observed, observedID)
    }

    func attached(facts: NativePopupFacts<Node, Process>, same: (Node, Node) -> Bool) throws -> Bool {
        guard try facts.process() == process, try facts.windowID(owner) == ownerID,
            let list = ancestors.last, try facts.role(list) == "AXList", try Self.isItem(facts.role(element)),
            let parent = try facts.parent(element), same(parent, list),
            try NativeQtComboChoice.acceptsWindowIDs(popup: popupID, owner: ownerID,
                members: [facts.windowID(list), facts.windowID(element)])
        else { return false }
        if ownerID == popupID {
            // Inline lists have only the retained path inside the original window.
            guard same(owner, popup), let start = ancestors.lastIndex(where: { same($0, owner) }) else { return false }
            return try ObservedPath.matches(Array(ancestors[start...]) + [element], root: owner, same: same,
                children: { try facts.children($0) ?? [] })
        }
        return try facts.windowID(popup) == popupID && NativePopupAttachment.isListSurface(popup, id: popupID, facts: facts)
            && NativePopupAttachment.containsList(list, in: facts.children(popup), same: same)
            && LocalMenuAttachment.confirms(
                leaf: element, ancestors: ancestors, window: owner, requireKnownRoles: true, same: same,
                role: facts.role, children: { try facts.children($0) ?? [] })
    }

    func permitsScroll(
        windowHit: UInt32?, pointHit: Node?, facts: NativePopupFacts<Node, Process>, same: (Node, Node) -> Bool
    ) throws -> Bool {
        guard windowHit == popupID, let hit = pointHit, let list = ancestors.last,
            try attached(facts: facts, same: same) else { return false }
        // At a wheel anchor the target row is still off screen. The list itself
        // or a different visible child can receive the wheel, but never the click.
        if same(hit, list) { return true }
        guard let parent = try facts.parent(hit), same(parent, list) else { return false }
        return try facts.children(list)?.contains { same($0, hit) } == true
    }

    func exposure(
        windowHit: UInt32?, pointHit: Node?, facts: NativePopupFacts<Node, Process>, same: (Node, Node) -> Bool
    ) throws -> NativeGlobalClickTarget.Exposure {
        let physical = NativeGlobalClickTarget.Exposure(window: popupID, hit: windowHit)
        guard physical == .target else { return physical }
        guard let pointHit, same(pointHit, element), try attached(facts: facts, same: same)
        else { return .otherControl }
        return .target
    }
}
