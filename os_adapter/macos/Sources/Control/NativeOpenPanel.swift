// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A short-lived, session-local handoff. No path, filename, title, URL or screenshot crosses this boundary.
@MainActor final class NativeOpenPanel {
    private struct Origin {
        let token: String
        let deadline: TimeInterval
        let process: NativeProcessIdentity
        let owner: NSRunningApplication
        let windowID: CGWindowID
        let window: AXUIElement
    }

    struct Match {
        let sheet: AXUIElement
        let button: AXUIElement

        func matches(_ other: Self) -> Bool {
            CFEqual(sheet, other.sheet) && CFEqual(button, other.button)
        }
    }

    private var origin: Origin?
    private var selected: Match?

    func prepare(_ raw: Any?, directory: NativeDirectory) throws -> [String: Any] {
        origin = nil
        selected = nil
        let fields = try object(raw, keys: ["pid", "instance", "rootWindow", "surface"])
        let (_, surface) = try directory.windowScope(
            instance: string(fields["instance"], label: "instance"),
            root: string(fields["rootWindow"], label: "rootWindow"),
            surface: string(fields["surface"], label: "surface"))
        let pid = surface.owner.processIdentifier
        guard try number(fields["pid"], label: "pid") == Double(pid),
              surface.window == fields["rootWindow"] as? String,
              let native = surface.native, native.process.pid == pid,
              let focus = Self.focused(pid), focus.id == native.mapping.id
        else { throw Self.stale("panel_origin_mismatch") }
        let source = Origin(
            token: UUID().uuidString, deadline: ProcessInfo.processInfo.systemUptime + 60,
            process: native.process, owner: surface.owner, windowID: native.mapping.id, window: focus.element)
        let active = try foreground(source)
        guard CFEqual(active, source.window), Self.role(active) == kAXWindowRole,
              Self.identifier(active) != "open-panel", try sheets(source).isEmpty
        else { throw Self.stale("panel_already_present") }
        try RequestDiagnostics.checkCancellation()
        origin = source
        return ["ticket": source.token]
    }

    func observe(_ raw: Any?) throws -> [String: Any] {
        let source = try resolve(raw)
        do {
            guard let current = try sample(source) else {
                if selected != nil { throw Self.stale("panel_disappeared") }
                return ["status": "pending"]
            }
            if let selected, !selected.matches(current) { throw Self.stale("panel_changed") }
            selected = current
            return ["status": "open"]
        } catch {
            origin = nil
            selected = nil
            throw error
        }
    }

    func cancel(_ raw: Any?, recordEffect: () -> Void) async throws -> [String: Any] {
        let source = try resolve(raw)
        let expected = selected
        // Consume before waiting for the desktop lease. A disconnect or uncertain AX reply can never re-arm it.
        origin = nil
        selected = nil
        guard let expected else { return Self.result("notDispatched", "panel_not_observed") }
        let lease = try await DesktopLease.acquire(until: RequestDiagnostics.deadline)
        defer { lease.release() }
        do {
            try BackgroundTarget(source.owner).validate(input: true)
            guard let actual = try sample(source), expected.matches(actual)
            else { return Self.result("notDispatched", "panel_changed") }
        } catch {
            try RequestDiagnostics.rethrowCancellation(error)
            return Self.result("notDispatched", "panel_binding_lost")
        }
        try RequestDiagnostics.checkCancellation()
        recordEffect()
        let status = AXUIElementPerformAction(expected.button, kAXPressAction as CFString)
        guard status == .success else { return Self.result("unknown", "cancel_unconfirmed") }
        let stop = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 4)
        while !Task.isCancelled && ProcessInfo.processInfo.systemUptime + 0.05 < stop {
            if let active = try? foreground(source), CFEqual(active, source.window),
               (try? sheets(source).isEmpty) == true {
                return Self.result("dispatched", "panel_closed", closed: true)
            }
            try? await Task.sleep(nanoseconds: 40_000_000)
        }
        return Self.result("dispatched", "close_unverified")
    }

    private static func result(_ dispatch: String, _ reason: String, closed: Bool = false) -> [String: Any] {
        ["dispatch": dispatch, "reason": reason, "closed": closed]
    }

    private func resolve(_ raw: Any?) throws -> Origin {
        let fields = try object(raw, keys: ["ticket"])
        guard let origin, origin.token == fields["ticket"] as? String,
              ProcessInfo.processInfo.systemUptime < origin.deadline
        else { throw Self.stale("panel_ticket_invalid") }
        return origin
    }

    // Chrome can take longer than 50 ms to publish the new AX sheet.
    // Only lengthen this read, inside the existing request deadline.
    private static func focused(_ pid: pid_t) -> NativeForegroundWindow? {
        let remaining = (RequestDiagnostics.deadline ?? .infinity) - ProcessInfo.processInfo.systemUptime
        guard remaining > 0.001 else { return nil }
        return NativeForegroundWindow.focused(pid, timeout: Float(min(0.8, remaining)))
    }

    private func foreground(_ source: Origin) throws -> AXUIElement {
        try RequestDiagnostics.checkCancellation()
        let pid = source.process.pid
        guard ProcessInfo.processInfo.systemUptime < source.deadline, !source.owner.isTerminated,
              NSWorkspace.shared.frontmostApplication?.processIdentifier == pid,
              NativeProcessIdentity.read(pid) == source.process
        else { throw Self.stale("panel_focus_lost") }
        guard let focus = Self.focused(pid) else { throw Self.stale("panel_focus_unavailable") }
        guard BackgroundEvents.nativeWindowID(source.window) == source.windowID
        else { throw Self.stale("panel_window_changed") }
        return focus.element
    }

    private func sheets(_ source: Origin) throws -> [AXUIElement] {
        guard let children = AXAccess.elements(source.window, kAXChildrenAttribute, limit: 128)
        else { throw Self.stale("panel_root_unavailable") }
        var found: [AXUIElement] = []
        for child in children {
            guard let role = Self.role(child) else { throw Self.stale("panel_child_unavailable") }
            if role == kAXSheetRole { found.append(child) }
        }
        return found
    }

    private func sample(_ source: Origin) throws -> Match? {
        let focus = try foreground(source)
        let attached = try sheets(source)
        guard let panel = attached.first else {
            if !CFEqual(focus, source.window) { throw Self.stale("panel_window_changed") }
            return nil
        }
        guard attached.count == 1, Self.owned(panel, by: source.process.pid),
              Self.identifier(panel) == "open-panel",
              let parent = AXAccess.element(panel, kAXParentAttribute), CFEqual(parent, source.window)
        else { throw Self.stale("panel_not_owned") }
        guard let button = Self.cancelButton(panel) else {
            if selected != nil { throw Self.stale("panel_button_changed") }
            return nil
        }
        let current = try foreground(source)
        guard CFEqual(current, panel) || CFEqual(current, source.window),
              Self.role(button) == kAXButtonRole, AXAccess.enabled(button) == true,
              Self.identifier(button) == "CancelButton", Self.contains(panel, button)
        else { throw Self.stale("panel_receiver_changed") }
        return Match(sheet: panel, button: button)
    }

    private static func cancelButton(_ sheet: AXUIElement) -> AXUIElement? {
        if let cancel = AXAccess.element(sheet, kAXCancelButtonAttribute) { return cancel }
        // Some NSOpenPanel providers expose the button only through layout groups.
        // Deliberately never descend into lists, rows, browsers, text inputs, tables or web areas.
        var queue = [sheet]
        var seen = Set<AXUIElement>()
        var matches = Set<AXUIElement>()
        while let container = queue.popLast() {
            if !seen.insert(container).inserted { continue }
            guard seen.count < 32, let children = AXAccess.elements(container, kAXChildrenAttribute, limit: 64)
            else { return nil }
            for child in children {
                let role = Self.role(child)
                if role == kAXButtonRole, Self.identifier(child) == "CancelButton" { matches.insert(child) }
                if role == kAXGroupRole || role == kAXSplitGroupRole { queue.append(child) }
            }
        }
        return matches.count == 1 ? matches.first : nil
    }

    private static func contains(_ sheet: AXUIElement, _ button: AXUIElement) -> Bool {
        var item = button
        for _ in 0..<12 {
            guard let parent = AXAccess.element(item, kAXParentAttribute) else { return false }
            if CFEqual(parent, sheet) { return true }
            if role(parent) == kAXWindowRole || role(parent) == kAXSheetRole { return false }
            item = parent
        }
        return false
    }

    private static func role(_ item: AXUIElement) -> String? {
        AXAccess.read(item, kAXRoleAttribute).value as? String
    }

    private static func identifier(_ item: AXUIElement) -> String? {
        AXAccess.read(item, kAXIdentifierAttribute).value as? String
    }

    private static func owned(_ item: AXUIElement, by pid: pid_t) -> Bool {
        var owner: pid_t = 0
        return AXUIElementGetPid(item, &owner) == .success && owner == pid
    }

    private static func stale(_ reason: String) -> DriverError {
        DriverError(reason, code: .staleTarget)
    }
}
