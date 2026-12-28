// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// The exact window at a foreground claim. This never chooses an input target
/// or restores an editor/selection, and is not a desktop history service.
@MainActor struct NativeForegroundWindow {
    let element: AXUIElement
    let id: CGWindowID?

    func matches(_ other: Self?) -> Bool {
        guard let other else { return false }
        return CFEqual(element, other.element) || id != nil && id == other.id
    }

    static func focused(_ pid: pid_t) -> Self? {
        let root = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(root, 0.05)
        guard let element = AXAccess.element(root, kAXFocusedWindowAttribute) else { return nil }
        AXUIElementSetMessagingTimeout(element, 0.05)
        var owner: pid_t = 0
        guard AXUIElementGetPid(element, &owner) == .success, owner == pid else { return nil }
        return .init(element: element, id: BackgroundEvents.nativeWindowID(element))
    }

    static func presented(_ window: CGWindowID, in rows: [[String: Any]]) -> Bool {
        guard WindowServerInfo.onScreenWindows(query: { _, _ in rows })?.contains(window) == true else {
            return false
        }
        return !coveredByAnotherApplication(window, in: rows)
    }

    /// Focus and an on-screen WindowServer entry can both survive behind
    /// another process. Only ordinary overlapping windows above the target
    /// contradict presentation. Do not promote a document over its own panel.
    static func coveredByAnotherApplication(_ window: CGWindowID, in rows: [[String: Any]]) -> Bool {
        let order = NativeWindowOrder.regularWindows(in: rows.filter {
            ($0[kCGWindowAlpha as String] as? Double ?? 1) > 0
        })
        guard let index = order.firstIndex(where: { $0.id == window }) else { return false }
        let target = order[index]
        return order[..<index].contains { $0.pid != target.pid && $0.frame.intersects(target.frame) }
    }

    func restore(_ application: NSRunningApplication, check: () throws -> Void,
                 onPreparation: (String) -> Void) throws -> Bool {
        if matches(Self.focused(application.processIdentifier)) { return false }
        try check()
        var pid: pid_t = 0
        guard AXUIElementGetPid(element, &pid) == .success, pid == application.processIdentifier,
            AXAccess.read(element, kAXRoleAttribute).value != nil else {
            throw DriverError("original foreground window is unavailable", code: .staleTarget)
        }
        var actions: CFArray?
        var invoked = false
        if AXUIElementCopyActionNames(element, &actions) == .success,
            (actions as? [String])?.contains(kAXRaiseAction) == true {
            try check()
            onPreparation("return original foreground window")
            let activity = NativeInputActivity.begin(device: .focus, transport: .accessibility,
                mechanism: "AXRaiseReturn", pid: pid, stage: .cleanup)
            let status = AXMessaging.performAction(element, kAXRaiseAction as CFString)
            activity?.returned(status: Int(status.rawValue))
            invoked = true
            if status == .invalidUIElement { throw DriverError("original foreground window ended", code: .staleTarget) }
        }
        try NativeDocumentContext(application: application, window: element).select(
            check: check, onPreparation: { detail in invoked = true; onPreparation(detail) }, onNativePreparation: { _ in })
        return invoked
    }
}

extension NativeForegroundWindow {
    /// Invoked only during explicit foreground operations, never as a side effect of observation.
    func restoreIfMinimized(check: () throws -> Void, onPreparation: (String) -> Void) throws {
        guard AXAccess.read(element, kAXMinimizedAttribute).value as? Bool == true else { return }
        try check()
        try NativeInputActivity.$stage.withValue(.preparation) {
            _ = try AXMessaging.setAttributeValue(element, kAXMinimizedAttribute as CFString, kCFBooleanFalse,
                                                  window: id, timeout: 0.15) {
                try check()
                onPreparation("restore minimized target window")
            }
        }
    }
}

extension NativeFixedInputWindow {
    /// The outcome is sampled on the original process and AX window. Merely accepting an
    /// activation request does not establish that the document is visible.
    @MainActor func show(receipt: NativeExecutionReceipt, check: @escaping @MainActor () throws -> Void,
                         dispatch: @MainActor () -> Void) async throws {
        let target = BackgroundTarget(application)
        let original = NativeForegroundWindow(element: window, id: BackgroundEvents.nativeWindowID(window))
        func confirmed() -> Bool {
            guard target.isForeground, !application.isHidden,
                  original.matches(.focused(application.processIdentifier)) else { return false }
            if let id = original.id {
                guard let rows = NativeUserWindowOrder.rows() else { return false }
                return NativeForegroundWindow.presented(id, in: rows)
            }
            return AXAccess.read(window, kAXMinimizedAttribute).value as? Bool == false
        }
        try check()
        try target.validate(input: true)
        if !confirmed() {
            if !target.isForeground || application.isHidden {
                let activation = try await ForegroundActivation.request(
                    target, check: check, onCleanupUnknown: receipt.recordCleanupUnknown, stage: .preparation)
                if activation.invoked { receipt.recordPreparation("request target application foreground") }
            }
            try check()
            try target.validate(input: true)
            try original.restoreIfMinimized(check: check, onPreparation: receipt.recordPreparation)
            if !confirmed() {
                try check()
                _ = AXMessaging.performAction(window, kAXRaiseAction as CFString, window: original.id, timeout: 0.15) {
                    dispatch()
                }
            }
            let deadline = ProcessInfo.processInfo.systemUptime + 0.9
            while !confirmed() {
                try check()
                try target.validate(input: true)
                guard ProcessInfo.processInfo.systemUptime < deadline else {
                    throw DriverError("target window foreground could not be confirmed", code: .inputUnavailable)
                }
                try await Task.sleep(for: .milliseconds(15))
            }
        }
        if receipt.dispatch == "unknown" { receipt.dispatch = "dispatched" }
        receipt.confirmation = "confirmed"
        receipt.detail = "The original window is visible in the foreground."
    }
}
