// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A destination retained for one foreground input. WindowServer still routes the physical events.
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

    enum Exposure: Equatable {
        case target, otherWindow(CGWindowID), otherControl, unresolved

        init(window: CGWindowID, hit: CGWindowID?) {
            guard let hit else { self = .unresolved; return }
            self = hit == window ? .target : .otherWindow(hit)
        }

        var failure: String {
            switch self {
            case .target: "the target point is exposed while another application holds the foreground"
            case .otherWindow(let id): "window \(id) receives the screen point of the requested window"
            case .otherControl: "another control receives the requested screen point"
            case .unresolved: "the input receiver at the requested screen point could not be identified"
            }
        }
    }

    private func exposure(at point: CGPoint) -> Exposure {
        if let window { return Exposure(window: window, hit: BackgroundEvents.inputWindow(at: point)) }
        // Some system controls (e.g. a menu bar item) have no AX window.
        guard let element, let hit = NativeInputWindowQuery.pointHit(at: point).element else { return .unresolved }
        return CFEqual(hit, element) ? .target : .otherControl
    }

    func exposedPoint() throws -> CGPoint {
        let at = try point()
        let hit = exposure(at: at)
        guard hit == .target else { throw DriverError(hit.failure, code: .inputUnavailable) }
        return at
    }

    private func originalWindow(_ id: CGWindowID) -> AXUIElement? {
        if let windowElement, BackgroundEvents.nativeWindowID(windowElement) == id { return windowElement }
        let root = AXUIElementCreateApplication(application.processIdentifier)
        AXMessaging.configure(root, timeout: 0.1)
        return AXAccess.elements(root, kAXWindowsAttribute, limit: 256)?.first { BackgroundEvents.nativeWindowID($0) == id }
    }

    private func windowExposure() -> Exposure {
        guard let window else { return .target }
        guard let focused = NativeForegroundWindow.focused(application.processIdentifier) else { return .unresolved }
        if let windowElement, CFEqual(windowElement, focused.element) { return .target }
        return Exposure(window: window, hit: focused.id)
    }

    private var focused: Bool {
        guard let element else { return true }
        let root = AXUIElementCreateApplication(application.processIdentifier)
        if let current = AXAccess.element(root, kAXFocusedUIElementAttribute), CFEqual(current, element) { return true }
        return AXAccess.read(element, kAXFocusedAttribute).value as? Bool == true
    }

    func checkReceiver(requireFocus: Bool = true) throws {
        guard BackgroundTarget(application).isForeground, windowExposure() == .target,
              !requireFocus || focused else {
            throw DriverError("the requested foreground receiver is unavailable", code: .inputUnavailable)
        }
    }

    func prepareReceiver(receipt: NativeExecutionReceipt, check: @escaping @MainActor () throws -> Void,
                         requireFocus: Bool = true) async throws {
        _ = try await prepare(at: .zero, receipt: receipt, check: check, keyboard: true)
        if requireFocus, let element, !focused {
            try check()
            NativeInputActivity.$stage.withValue(.preparation) {
                _ = AXMessaging.setAttributeValue(element, kAXFocusedAttribute as CFString, kCFBooleanTrue,
                                                  window: window, timeout: 0.15) {
                    receipt.recordPreparation("focus requested control")
                }
            }
            let deadline = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.4)
            while !focused && ProcessInfo.processInfo.systemUptime < deadline {
                try check()
                try await Task.sleep(for: .milliseconds(12))
            }
        }
        try checkReceiver(requireFocus: requireFocus)
    }

    func perform(_ request: NativeObjectIntent, dispatch: () throws -> Void) throws {
        guard let element else { throw DriverError("action requires a control", code: .invalidRequest) }
        var raw: CFArray?
        guard AXUIElementCopyActionNames(element, &raw) == .success, let actions = raw as? [String] else {
            throw DriverError("could not read the control's actions", code: .inputUnavailable)
        }
        var name = request.value ?? kAXShowMenuAction
        if request.kind == "openMenu", !actions.contains(name), actions.contains(kAXPressAction),
           NativeMenuCommandPolicy.hasSubmenu(element) == true {
            name = kAXPressAction
        }
        guard actions.contains(name) else {
            throw DriverError("the control does not offer the requested action", code: .inputUnavailable)
        }
        try checkReceiver(requireFocus: false)
        try dispatch()
        let status = AXMessaging.performAction(element, name as CFString, window: window)
        guard status == .success else {
            throw DriverError("foreground action returned AX error \(status.rawValue)", code: .inputUnavailable)
        }
    }

    func prepare(at initial: CGPoint, receipt: NativeExecutionReceipt,
                 check: @escaping @MainActor () throws -> Void, keyboard: Bool = false) async throws -> CGPoint {
        func location() throws -> CGPoint { keyboard ? initial : try point() }
        func receiver(at point: CGPoint) -> Exposure { keyboard ? windowExposure() : exposure(at: point) }
        try check()
        let target = BackgroundTarget(application)
        try target.validate(input: true)
        let regularWindow = window != nil && application.activationPolicy == .regular
        var at = initial
        var hit = receiver(at: at)
        if !keyboard, !regularWindow, hit == .target { return at }
        var recovery: ForegroundActivation.Recovery?
        defer { recovery?.stop() }
        if !target.isForeground {
            if regularWindow { recovery = .watchingPrevious(for: application) }
            _ = try await ForegroundActivation.request(target, check: check, onCleanupUnknown: receipt.recordCleanupUnknown,
                                                       stage: .preparation)
            receipt.recordPreparation("request target application foreground")
            at = try location()
            hit = receiver(at: at)
        }
        if let window {
            // An exposed document can still spend the first mouse-down selecting itself.
            // Only a positively identified sibling warrants preparing the document's key state.
            let focused = regularWindow ? NativeForegroundWindow.focused(application.processIdentifier)?.id : nil
            if hit != .target || (focused != nil && focused != window), let original = originalWindow(window) {
                let siblingIsKey = focused != nil && focused != window
                let select = siblingIsKey && AXAccess.read(original, kAXSubroleAttribute).value as? String == kAXStandardWindowSubrole
                if hit != .target || select {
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
                    at = try location()
                    hit = receiver(at: at)
                }
            }
        }
        let started = ProcessInfo.processInfo.systemUptime
        let deadline = min(RequestDiagnostics.deadline ?? .infinity, started + 0.9)
        lazy var applicationAX = AXUIElementCreateApplication(application.processIdentifier)
        while true {
            try check()
            let foreground = target.isForeground
            if hit == .target, foreground || (!keyboard && !regularWindow) { return at }
            if ProcessInfo.processInfo.systemUptime >= deadline {
                throw DriverError(keyboard ? "the original window did not acquire keyboard focus" : hit.failure,
                                  code: .inputUnavailable)
            }
            if try recovery?.prepareForeground(
                started: started, deadline: deadline, application: applicationAX, window: window,
                validate: {
                    try check()
                    try target.validate(input: true)
                    _ = try location()
                    try check()
                }, record: {
                    receipt.recordPreparation("request target application foreground through accessibility")
                }) != true {
                try await Task.sleep(for: .milliseconds(12))
            }
            at = try location()
            hit = receiver(at: at)
        }
    }

}
