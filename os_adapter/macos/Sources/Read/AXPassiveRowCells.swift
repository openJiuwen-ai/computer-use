// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices

@MainActor enum AXPassiveRowCells {
    /// Querying a view-backed cell's contents or positional identity can materialize
    /// its view and move the viewport. A column can expose the very same cell as a row.
    static func isOffscreen(
        _ cell: AXUIElement, role: String? = nil,
        visibleCount: @MainActor (AXUIElement) -> Int? = visibleChildCount,
        advertisesReveal: @MainActor (AXUIElement) -> Bool = hasScrollToVisibleAttribute,
        owningRow: @MainActor (AXUIElement) -> AXUIElement? = parentRow,
        withinBudget: () throws -> Bool
    ) rethrows -> Bool {
        guard try withinBudget(), (role ?? AXAccess.read(cell, kAXRoleAttribute).value as? String) == kAXCellRole,
            try withinBudget(), advertisesReveal(cell), try withinBudget(), let row = owningRow(cell),
            try withinBudget() else { return false }
        return visibleCount(row) == 0
    }

    private static func parentRow(_ cell: AXUIElement) -> AXUIElement? {
        guard let parent = AXAccess.element(cell, kAXParentAttribute),
            AXAccess.read(parent, kAXRoleAttribute).value as? String == kAXRowRole else { return nil }
        return parent
    }

    private static func visibleChildCount(_ row: AXUIElement) -> Int? {
        var count = 0
        let status = AXUIElementGetAttributeValueCount(row, kAXVisibleChildrenAttribute as CFString, &count)
        return status == .success ? count : nil
    }

    private static func hasScrollToVisibleAttribute(_ cell: AXUIElement) -> Bool {
        var names: CFArray?
        return AXUIElementCopyAttributeNames(cell, &names) == .success
            && (names as? [String])?.contains("AXScrollToVisible") == true
    }
}
