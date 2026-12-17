// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// In an expanded AppKit combo AXWindow still names the document. The
/// choice, list and scroll area publish the distinct mouse window directly.
/// It need not appear in AXWindows. The document stays the input scope.
struct NativeComboListChoice: Equatable {
    let row: AXUIElement
    let list: AXUIElement
    let scroll: AXUIElement
    let combo: AXUIElement
    let document: AXUIElement
    let popup: CGWindowID

    static func == (lhs: Self, rhs: Self) -> Bool {
        lhs.popup == rhs.popup && CFEqual(lhs.row, rhs.row) && CFEqual(lhs.list, rhs.list)
            && CFEqual(lhs.scroll, rhs.scroll) && CFEqual(lhs.combo, rhs.combo) && CFEqual(lhs.document, rhs.document)
    }

    /// Keep the original forward path. A text field inside an ordinary
    /// (single-window) list continues to use the usual document pointer.
    @MainActor static func query(
        _ unit: NativeElementPointerUnit, ancestors: [AXUIElement],
        role: @MainActor (AXUIElement) -> String? = { AXAccess.read($0, kAXRoleAttribute).value as? String },
        windowID: @MainActor (AXUIElement) -> CGWindowID? = BackgroundEvents.nativeWindowID
    ) -> Self? {
        guard unit.singleLeftClick, unit.member == nil, ancestors.count >= 4,
            ancestors.contains(where: { CFEqual($0, unit.window) }) else { return nil }
        let path = ancestors.suffix(3)
        let list = path[path.endIndex - 1], scroll = path[path.endIndex - 2], combo = path[path.endIndex - 3]
        guard role(list) == kAXListRole, role(scroll) == kAXScrollAreaRole, role(combo) == kAXComboBoxRole,
            let popup = windowID(unit.element) ?? windowID(scroll) ?? windowID(list), popup != 0,
            let document = windowID(unit.window), popup != document
        else { return nil }
        return Self(row: unit.element, list: list, scroll: scroll, combo: combo, document: unit.window, popup: popup)
    }

    /// AXParent and AXWindow are logical relationships. A native number
    /// reported by an individual view identifies the event surface.
    static func accepts(
        expected: CGWindowID, document: CGWindowID?, row: CGWindowID?, list: CGWindowID?, scroll: CGWindowID?,
        expanded: Bool?
    ) -> Bool {
        expected != 0 && document != expected && expanded != false
            && [row, list, scroll].compactMap { $0 }.allSatisfy { $0 == expected }
    }

    func scrollsByPixel(_ region: AXUIElement) -> Bool {
        CFEqual(region, list) || CFEqual(region, scroll)
    }

    @MainActor func viewport(_ unit: NativeElementPointerUnit) throws -> NativeElementViewport {
        try RequestDiagnostics.checkCancellation()
        guard unit.singleLeftClick, unit.kind == .click, unit.member == nil, CFEqual(unit.element, row),
            CFEqual(unit.window, document)
        else { throw DriverError("the combo choice target changed", code: .staleTarget) }
        // Losing this mouse route must not suppress a separate row action.
        guard Self.accepts(
            expected: popup, document: BackgroundEvents.nativeWindowID(document),
            row: BackgroundEvents.nativeWindowID(row), list: BackgroundEvents.nativeWindowID(list),
            scroll: BackgroundEvents.nativeWindowID(scroll),
            expanded: AXAccess.read(combo, kAXExpandedAttribute).value as? Bool
        ) else { throw DriverError("the original combo list is no longer presented", code: .inputUnavailable) }
        let mapping = try NativeWindowUnit(application: unit.application, window: scroll).mapping(retainedID: popup)
        guard mapping.id == popup else {
            throw DriverError("the combo list changed its mouse window", code: .inputUnavailable)
        }
        // The combo's document may end above the entire popup. Only the
        // list's own scroll area and physical bounds clip its choices.
        // The choice and this scroll area share one native pixel grid.
        // The wheel is still followed by live geometry and hit sampling.
        let viewport = try NativeElementViewport.sample(
            element: row, window: combo, mapping: mapping, pixelScroll: scrollsByPixel)
        // A missing reverse path is common during scrolling. The pointer
        // still requires a live hit on the exact row or its unique region.
        if let path = viewport.parentPath, !path.elementsEqual([row, list, scroll, combo], by: CFEqual) {
            throw DriverError("the combo list no longer contains this row", code: .inputUnavailable)
        }
        return viewport
    }

    /// A document of this same process may cover the popup. Its AX hit
    /// supplies no row; only a distinct, unique region of the live list can.
    static func ownsPoint<Node>(
        _ point: CGPoint, selected: Node, frame: CGRect, children: [Node]?,
        same: (Node, Node) -> Bool, bounds: (Node) throws -> CGRect?
    ) rethrows -> Bool {
        guard let children, frame.contains(point) else { return false }
        var found = false
        for node in children {
            if same(selected, node) {
                if found { return false }
                found = true
            } else {
                guard let rect = try bounds(node), !rect.isNull, !rect.isInfinite,
                    NativeElementHitSelection.uniqueChildRegion(at: point, selected: frame, siblings: [rect])
                else { return false }
            }
        }
        return found
    }

    static func rows<Node>(
        at selected: Node, same: (Node, Node) -> Bool, read: (String) -> [Node]?
    ) -> [Node]? {
        // Offscreen siblings do not compete for a point in the viewport.
        // Some providers expose no visible subset or omit the focused row.
        if let visible = read(kAXVisibleChildrenAttribute), visible.contains(where: { same($0, selected) }) {
            return visible
        }
        return read(kAXChildrenAttribute)
    }

    @MainActor func coversOnlyChoice(
        _ point: CGPoint, frame: CGRect, sibling: AXUIElement, mapping: WindowGeometry.WindowMapping,
        until: TimeInterval
    ) throws -> Bool {
        guard let cover = NativeInputWindowQuery.sibling(sibling, mapping: mapping),
            cover.frame.contains(point), AXAccess.read(sibling, kAXModalAttribute).value as? Bool != true
        else { return false }
        let rows = Self.rows(at: row, same: CFEqual) { AXAccess.elements(list, $0, limit: 128) }
        return try Self.ownsPoint(point, selected: row, frame: frame, children: rows, same: CFEqual) { node in
            try RequestDiagnostics.checkCancellation()
            guard ProcessInfo.processInfo.systemUptime < until else { return nil }
            return WindowGeometry.hint(node)?.frame
        }
    }

    /// The disclosure is the combo's own subcontrol. Selecting a document
    /// before pressing it can dismiss the list again on restoration.
    static func isDisclosure<Node>(
        _ button: Node, parent: Node, same: (Node, Node) -> Bool, role: (Node) -> String?,
        expanded: (Node) -> Bool?, owner: (Node) -> Node?, children: (Node) -> [Node]?
    ) -> Bool {
        guard role(parent) == kAXComboBoxRole, expanded(parent) != nil,
            let current = owner(button), same(current, parent), let members = children(parent)
        else { return false }
        let buttons = members.filter { role($0) == kAXButtonRole }
        return buttons.count == 1 && same(buttons[0], button)
    }
}
