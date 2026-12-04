// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Focus preparation and last-moment keyboard checks for an addressed agent object.
@MainActor extension IsolatedObjectTarget {
    func requireKeyboardReceiver(scope: IsolatedTargetInput.Scope) throws {
        let pid = foreground.application.processIdentifier
        guard NSWorkspace.shared.frontmostApplication?.processIdentifier == pid else {
            throw DriverError("the addressed application does not own keyboard focus", code: .inputUnavailable)
        }
        if scope == .application { return }
        guard let current = NativeForegroundWindow.focused(pid),
              (foreground.window != nil && current.id == foreground.window)
                || foreground.windowElement.map({ CFEqual(current.element, $0) }) == true
        else { throw DriverError("the addressed window does not own keyboard focus", code: .inputUnavailable) }
        if scope == .window { return }
        if let element = foreground.element, let focus = AXAccess.element(AXUIElementCreateApplication(pid), kAXFocusedUIElementAttribute) {
            if CFEqual(element, focus) { return }
            let deadline = min(RequestDiagnostics.deadline ?? .infinity,
                               ProcessInfo.processInfo.systemUptime + NativeWindowContentBranch.maxDuration)
            if scope == .container, try NativeWindowContentBranch.path(from: focus, to: element, until: deadline) != nil {
                return
            }
        }
        throw DriverError("keyboard focus is outside the original element", code: .inputUnavailable)
    }

    func prepareKeyboard(scope: IsolatedTargetInput.Scope, receipt: NativeExecutionReceipt,
                         check: @escaping @MainActor () throws -> Void) async throws {
        try check()
        if (try? requireKeyboardReceiver(scope: scope)) != nil { return }
        let target = BackgroundTarget(foreground.application)
        try target.validate(input: true)
        if !target.isForeground {
            _ = try await ForegroundActivation.request(target, check: check, onCleanupUnknown: receipt.recordCleanupUnknown,
                                                       stage: .preparation)
            receipt.recordPreparation("request target application foreground")
        }
        try await waitFor(check: check) { target.isForeground }
        if scope == .application { return try requireKeyboardReceiver(scope: scope) }
        guard let original = foreground.windowElement ?? foreground.window.flatMap(foreground.originalWindow) else {
            throw DriverError("the original keyboard window is unavailable", code: .inputUnavailable)
        }
        if (try? requireKeyboardReceiver(scope: .window)) == nil {
            try NativeDocumentContext(application: foreground.application, window: original).select(
                requireSelection: true, check: check, onPreparation: receipt.recordPreparation, onNativePreparation: { _ in })
            try await waitFor(check: check) { (try? self.requireKeyboardReceiver(scope: .window)) != nil }
        }
        if scope == .element, let element = foreground.element, (try? requireKeyboardReceiver(scope: scope)) == nil {
            try check()
            guard AXAccess.writable(element, kAXFocusedAttribute).value == true else {
                throw DriverError("the bound element cannot take focus", code: .inputUnavailable)
            }
            try requireKeyboardReceiver(scope: .window)
            _ = AXMessaging.setAttributeValue(element, kAXFocusedAttribute as CFString, kCFBooleanTrue,
                                               window: foreground.window, timeout: 0.15) {
                receipt.recordPreparation("focus the original element in the foreground window")
            }
            try await waitFor(check: check) { (try? self.requireKeyboardReceiver(scope: scope)) != nil }
        }
        try requireKeyboardReceiver(scope: scope)
    }

    private func waitFor(check: () throws -> Void, ready: () -> Bool) async throws {
        let limit = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.9)
        while !ready() {
            try check()
            guard ProcessInfo.processInfo.systemUptime < limit else {
                throw DriverError("the original keyboard receiver did not become ready", code: .inputUnavailable)
            }
            try await Task.sleep(for: .milliseconds(12))
        }
    }

}
