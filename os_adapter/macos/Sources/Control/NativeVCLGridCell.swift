// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Aqua VCL translates a SalFrameView mouse event using the system cursor. Its
/// spreadsheet cell's AXFocused setter instead calls SetCursor on that cell.
struct NativeVCLGridCell: Equatable {
    static let family = "macos.axSelection.vclGridCell.v1"
    let application: NSRunningApplication
    let process: NativeProcessIdentity
    let window: AXUIElement
    let windowID: CGWindowID
    let cell: AXUIElement
    let table: AXUIElement
    let directMembershipConfirmed: Bool
    var pixels: CGPoint? = nil

    static func == (lhs: Self, rhs: Self) -> Bool {
        lhs.process == rhs.process && lhs.windowID == rhs.windowID && lhs.pixels == rhs.pixels
            && CFEqual(lhs.cell, rhs.cell) && CFEqual(lhs.table, rhs.table) && CFEqual(lhs.window, rhs.window)
    }

    static func publishesRowEditor<Node>(
        _ editor: Node, rows: [Node]?, role: (Node) -> String?, children: (Node) -> [Node]?,
        same: (Node, Node) -> Bool
    ) -> Bool {
        var visited = [Node]()
        for row in rows ?? [] where role(row) == kAXRowRole {
            var pending = children(row) ?? []
            while let member = pending.popLast() {
                if same(member, editor) { return true }
                guard visited.count < 128 else { return false }
                guard !visited.contains(where: { same($0, member) }), let memberRole = role(member),
                    ![kAXTableRole, kAXOutlineRole, kAXWindowRole, kAXSheetRole].contains(memberRole) else { continue }
                visited.append(member)
                pending += children(member) ?? []
            }
        }
        return false
    }

    @MainActor static func sample(_ element: AXUIElement, role: String?, in application: NSRunningApplication) -> Self? {
        guard role == kAXTextFieldRole,
            let parent = AXAccess.element(element, kAXParentAttribute),
            AXAccess.read(parent, kAXRoleAttribute).value as? String == kAXTableRole,
            let window = AXAccess.element(element, kAXWindowAttribute), let id = BackgroundEvents.nativeWindowID(window),
            AXAccess.element(parent, kAXWindowAttribute).map({ CFEqual($0, window) }) == true,
            let process = NativeProcessIdentity.read(application.processIdentifier),
            [element, parent, window].allSatisfy({ object in
                var pid: pid_t = 0
                return AXUIElementGetPid(object, &pid) == .success && pid == process.pid
                    && BackgroundEvents.accessibilityProcessID(object).map { $0 == process.pid } != false
            }), NativeMappedInputProvider.aquaVCL.isLoaded(in: process)
        else { return nil }
        // A published row editor uses its native mouse receiver, even when the
        // process also maps Aqua VCL and the editor advertises a table parent.
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.06)
        func members(_ node: AXUIElement, _ attribute: String) -> [AXUIElement]? {
            try? AXMessaging.read(node, until: deadline) { AXAccess.elements(node, attribute, limit: 128) }
        }
        let visible = members(parent, kAXVisibleRowsAttribute)
        let rows = visible?.isEmpty == false ? visible : members(parent, kAXRowsAttribute)
        guard !publishesRowEditor(element, rows: rows, role: { node in
            try? AXMessaging.read(node, until: deadline) { AXAccess.read(node, kAXRoleAttribute).value as? String }
        }, children: { members($0, kAXChildrenAttribute) }, same: CFEqual) else { return nil }
        // Calc publishes the cell itself as a direct child. A complete list
        // excluding it rules out this mechanism. An unreadable list cannot
        // authorize AX selection or establish that a raw mouse is independent
        // of the real cursor.
        let membership = publishesDirectCell(element, in: parent)
        guard membership != false else { return nil }
        return .init(application: application, process: process, window: window, windowID: id, cell: element, table: parent,
                     directMembershipConfirmed: membership == true)
    }

    private var withoutPixels: Self {
        var original = self
        original.pixels = nil
        return original
    }

    static let cursorReason = "This spreadsheet grid reads the system cursor, which is outside the requested point."
    var pointerRefusal: String {
        directMembershipConfirmed ? Self.cursorReason
            : "The table's child list is incomplete and the system cursor is outside the requested point."
    }

    static func mouseIsAt(_ cursor: CGPoint?, point: CGPoint) -> Bool {
        guard let cursor else { return false }
        return abs(cursor.x - point.x) < 0.5 && abs(cursor.y - point.y) < 0.5
    }

    static func requireMousePosition(_ cursor: CGPoint?, at point: CGPoint) throws {
        guard mouseIsAt(cursor, point: point) else {
            throw DriverError(cursorReason,
                              code: .inputUnavailable, next: "Use an ordinary cell click to select the addressed cell.")
        }
    }

    /// Calc exposes the actual cell in the table's children, including for
    /// unsaved workbooks. Walk pages so early visible cells cost one AX read.
    static func containsCell<Node>(
        _ cell: Node, count: Int, page: (Int, Int) -> [Node]?, same: (Node, Node) -> Bool
    ) -> Bool? {
        guard count >= 0 else { return nil }
        var offset = 0
        while offset < count {
            if Task.isCancelled || RequestDiagnostics.deadline.map({ ProcessInfo.processInfo.systemUptime >= $0 }) == true {
                return nil
            }
            let size = min(count - offset, 128)
            guard let children = page(offset, size), !children.isEmpty, children.count <= size else { return nil }
            if children.contains(where: { same($0, cell) }) { return true }
            offset += children.count
        }
        return false
    }

    @MainActor private static func publishesDirectCell(_ cell: AXUIElement, in table: AXUIElement) -> Bool? {
        var total = 0
        guard AXUIElementGetAttributeValueCount(table, kAXChildrenAttribute as CFString, &total) == .success else { return nil }
        return containsCell(cell, count: total, page: { offset, size in
            var value: CFArray?
            guard AXUIElementCopyAttributeValues(table, kAXChildrenAttribute as CFString, offset, size, &value) == .success
            else { return nil }
            return value as? [AXUIElement]
        }, same: { CFEqual($0, $1) })
    }

    @MainActor var canSelect: Bool {
        guard directMembershipConfirmed, AXAccess.read(cell, kAXEnabledAttribute).value as? Bool == true,
            AXAccess.writable(cell, kAXFocusedAttribute).value == true else { return false }
        // A link or an editor nested in the cell owns its own click.
        var count = 0
        guard AXUIElementGetAttributeValueCount(cell, kAXChildrenAttribute as CFString, &count) == .success,
            count == 0, AXAccess.read(cell, kAXURLAttribute).value == nil else { return false }
        var actions: CFArray?
        return AXUIElementCopyActionNames(cell, &actions) == .success && (actions as? [String]) == []
    }

    @MainActor func select(capture: NativeCapture.Input? = nil, check: () throws -> Void,
                           dispatch: () throws -> Void, returned: () -> Void) throws -> NativeElementControl.ActionResult {
        try check()
        guard NativeProcessIdentity.read(application.processIdentifier) == process,
            let fresh = Self.sample(cell, role: AXAccess.read(cell, kAXRoleAttribute).value as? String,
                                    in: application),
            fresh == self.withoutPixels, fresh.canSelect
        else { throw NativeRouteUnavailable(description: "The original spreadsheet cell is unavailable.") }
        if let pixels {
            guard let capture, capture.mapping.id == windowID,
                let hit = NativeInputWindowQuery.pointHit(at: try NativePointerUnit(capture: capture).point(pixels),
                                                         application: process.pid).element, CFEqual(cell, hit)
            else { throw DriverError("The captured point no longer identifies the original cell.", code: .staleTarget) }
        }
        var called = false
        let status = try AXMessaging.setAttributeValue(cell, kAXFocusedAttribute as CFString, kCFBooleanTrue,
                                                       window: windowID) {
            try check()
            try dispatch()
            called = true
        }
        if called { returned() }
        guard status == .success else {
            if !called { throw NativeRouteUnavailable(description: "The original cell selection could not be sent.") }
            throw DriverError("The spreadsheet returned AX error \(status.rawValue) during cell selection.",
                              code: .executionUnknown, effect: .possible)
        }
        return .init(verified: false, detail: "Requested selection of the original spreadsheet cell.")
    }
}
