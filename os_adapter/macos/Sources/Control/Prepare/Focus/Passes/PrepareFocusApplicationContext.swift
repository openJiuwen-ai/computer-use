// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// PREPARE: optional local activity for the original window's process. This
/// never establishes key-window, pointer-hit or keyboard-receiver readiness.
@MainActor enum PrepareFocusApplicationContextPass {
    static func run(_ request: NativeFocusRequest) async throws {
        let checkOriginalScope: @MainActor () throws -> Void = {
            try request.check()
            try request.target.validate(input: true)
            guard request.window.pid == request.target.application.processIdentifier else {
                throw DriverError("focus window no longer belongs to the original process", code: .staleTarget)
            }
            try BackgroundEvents.requireWindowOwner(request.window)
        }
        // The unit invokes checkOriginalScope at entry, before querying AX.
        var context = NativeApplicationContextUnit(application: request.target.application)
        if request.preparesWindowCommand {
            context.commandWindow = request.window.id
            context.beforeInactivePost = { front in
                try orderColdCommandWindow(request, foreground: front, check: checkOriginalScope)
            }
        }
        _ = try await context.prepare(
            requirement: .optional,
            check: checkOriginalScope, onPreparation: request.onPreparation, onCleanupUnknown: request.onCleanupUnknown,
            onNativePreparation: request.onNativePreparation)
    }

    /// A process notification can make its frontmost sibling key before AXMain
    /// switches to the requested document. Only order two covered ordinary windows.
    static func precedingSibling(
        _ windows: [NativeWindowOrder.Window]?, pid: pid_t, target: CGWindowID, foreground: pid_t
    ) -> CGWindowID? {
        guard pid != foreground, let windows, let original = windows.firstIndex(where: { $0.pid == foreground }),
            let sibling = windows.firstIndex(where: { $0.pid == pid }), sibling > original,
            let index = windows.firstIndex(where: { $0.pid == pid && $0.id == target }), index > sibling,
            windows[original].frame.contains(windows[sibling].frame),
            windows[original].frame.contains(windows[index].frame)
        else { return nil }
        return windows[sibling].id
    }

    private static func orderColdCommandWindow(
        _ request: NativeFocusRequest, foreground: pid_t, check: () throws -> Void
    ) throws -> Bool {
        let pid = request.window.pid, id = request.window.id
        func sibling() -> CGWindowID? {
            precedingSibling(NativeWindowOrder.snapshot(), pid: pid, target: id, foreground: foreground)
        }
        guard let window = request.element, let first = sibling(), BackgroundEvents.nativeWindowID(window) == id else { return false }
        let root = AXUIElementCreateApplication(pid)
        AXUIElementSetMessagingTimeout(root, 0.1)
        guard let others = AXAccess.forwardMembers(AXAccess.read(root, kAXWindowsAttribute).value),
            let peer = others.first(where: { BackgroundEvents.nativeWindowID($0) == first }) else { return false }
        AXUIElementSetMessagingTimeout(peer, 0.1)
        guard [window, peer].allSatisfy({
                AXAccess.read($0, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole
                    && AXAccess.read($0, kAXModalAttribute).value as? Bool != true
            })
        else { return false }
        var actions: CFArray?
        guard AXUIElementCopyActionNames(window, &actions) == .success,
            (actions as? [String])?.contains(kAXRaiseAction) == true else { return false }
        try check()
        guard NSWorkspace.shared.frontmostApplication?.processIdentifier == foreground, sibling() == first,
            AXAccess.read(root, kAXFrontmostAttribute).value as? Bool == false else { return false }
        let detail = "order original window within inactive application"
        var called = false
        _ = AXMessaging.performAction(window, kAXRaiseAction as CFString, window: id) {
            called = true
            request.onPreparation(detail)
            request.onNativePreparation(.init(kind: .windowSelection, phase: .willSend, detail: detail, window: id))
        }
        if called {
            request.onNativePreparation(.init(kind: .windowSelection, phase: .returned, detail: detail, window: id))
        }
        return called
    }
}
