// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A destination retained for one explicit global click. WindowServer still routes the physical events.
@MainActor final class NativeGlobalClickTarget {
    private let application: NSRunningApplication
    private let window: CGWindowID?
    private let windowElement: AXUIElement?
    private let element: AXUIElement?
    let point: () throws -> CGPoint

    init(application: NSRunningApplication, window: CGWindowID?, windowElement: AXUIElement?,
         element: AXUIElement?, point: @escaping () throws -> CGPoint) {
        self.application = application
        self.window = window
        self.windowElement = windowElement
        self.element = element
        self.point = point
    }

    private func receivesClick(at point: CGPoint) -> Bool {
        if let window { return BackgroundEvents.inputWindow(at: point) == window }
        // Some system controls (e.g. a menu bar item) have no AX window.
        guard let element, let hit = NativeInputWindowQuery.pointHit(at: point).element else { return false }
        return CFEqual(hit, element)
    }

    func exposedPoint() throws -> CGPoint {
        let at = try point()
        guard receivesClick(at: at) else {
            throw DriverError("the target is no longer exposed at its screen point", code: .inputUnavailable)
        }
        return at
    }

    private func originalWindow(_ id: CGWindowID) -> AXUIElement? {
        if let windowElement, BackgroundEvents.nativeWindowID(windowElement) == id { return windowElement }
        let root = AXUIElementCreateApplication(application.processIdentifier)
        AXMessaging.configure(root, timeout: 0.1)
        return AXAccess.elements(root, kAXWindowsAttribute, limit: 256)?.first { BackgroundEvents.nativeWindowID($0) == id }
    }

    func prepare(at initial: CGPoint, receipt: NativeExecutionReceipt,
                 check: @escaping @MainActor () throws -> Void) async throws -> CGPoint {
        try check()
        let target = BackgroundTarget(application)
        try target.validate(input: true)
        let regularWindow = window != nil && application.activationPolicy == .regular
        var at = initial
        var exposed = receivesClick(at: at)
        if !regularWindow, exposed { return at }
        if !target.isForeground {
            _ = try await ForegroundActivation.request(target, check: check, onCleanupUnknown: receipt.recordCleanupUnknown,
                                                       stage: .preparation)
            receipt.recordPreparation("request target application foreground")
            at = try point()
            exposed = receivesClick(at: at)
        }
        if let window {
            // An exposed document can still spend the first mouse-down selecting itself.
            // Only a positively identified sibling warrants preparing the document's key state.
            let focused = regularWindow ? NativeForegroundWindow.focused(application.processIdentifier)?.id : nil
            if !exposed || (focused != nil && focused != window), let original = originalWindow(window) {
                let siblingIsKey = focused != nil && focused != window
                let select = siblingIsKey && AXAccess.read(original, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole
                if !exposed || select {
                    try check()
                    NativeInputActivity.$stage.withValue(.preparation) {
                        _ = AXMessaging.performAction(original, kAXRaiseAction as CFString, window: window, timeout: 0.15) {
                            receipt.recordPreparation("raise target window")
                        }
                    }
                    if select, NativeForegroundWindow.focused(application.processIdentifier)?.id != window,
                       AXAccess.writable(original, kAXMainAttribute).value == true {
                        try check()
                        NativeInputActivity.$stage.withValue(.preparation) {
                            _ = AXMessaging.setAttributeValue(original, kAXMainAttribute as CFString, kCFBooleanTrue,
                                                              window: window, timeout: 0.15) {
                                receipt.recordPreparation("select target document")
                            }
                        }
                    }
                    at = try point()
                    exposed = receivesClick(at: at)
                }
            }
        }
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.9)
        while true {
            try check()
            let foreground = target.isForeground
            if exposed, foreground || !regularWindow { return at }
            if ProcessInfo.processInfo.systemUptime >= deadline { break }
            try await Task.sleep(for: .milliseconds(12))
            at = try point()
            exposed = receivesClick(at: at)
        }
        throw DriverError("the requested window could not receive the foreground click at its target point",
                          code: .inputUnavailable)
    }

}
