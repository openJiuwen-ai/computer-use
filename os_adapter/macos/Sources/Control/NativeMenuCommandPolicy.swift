// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Electron reports the current AppKit event's source to its menu callback.
/// An addressed Press on an accelerator leaf can run a keyboard binding
/// instead of the menu command selected by a mouse click.
enum NativeMenuCommandPolicy {
    static let pointerFamily = "macos.menuCommand.windowDirected.v1"

    enum ClickEvidence { case ordinary, eventSensitiveProvider, unknown }

    static func clickEvidence(provider: Bool?, accelerator: Bool?, submenu: Bool?) -> ClickEvidence {
        if provider == false || accelerator == false || submenu == true { return .ordinary }
        if provider == true, accelerator == true, submenu == false { return .eventSensitiveProvider }
        return .unknown
    }

    @MainActor static func requiresPointer(
        application: NSRunningApplication, element: AXUIElement, role: String?
    ) -> Bool {
        guard role == nil || role == kAXMenuItemRole else { return false }
        let accelerator: Bool?
        switch AXAccess.read(element, kAXMenuItemCmdCharAttribute) {
        case .value(let value): accelerator = (value as? String).map { !$0.isEmpty }
        case .unavailable(.noValue): accelerator = false
        default: accelerator = nil
        }
        guard accelerator != false else { return false }
        let provider = NativeProcessIdentity.read(application.processIdentifier).flatMap {
            NativeMappedInputProvider.electron.presence(in: $0)
        }
        guard provider != false else { return false }
        return clickEvidence(provider: provider, accelerator: accelerator, submenu: hasSubmenu(element)) != .ordinary
    }

    @MainActor static func hasSubmenu(_ element: AXUIElement) -> Bool? {
        let children = AXAccess.read(element, kAXChildrenAttribute)
        let hasSubmenu: Bool?
        switch children {
        case .unsupported, .unavailable(.noValue): hasSubmenu = false
        case .value(let value):
            let roles = (value as? [AXUIElement]).flatMap { elements -> [String?]? in
                guard elements.count <= 64 else { return nil }
                return elements.map { AXAccess.read($0, kAXRoleAttribute).value as? String }
            }
            hasSubmenu = roles.flatMap { roles in
                roles.contains(kAXMenuRole) ? true : roles.contains(nil) ? nil : false
            }
        default: hasSubmenu = nil
        }
        return hasSubmenu
    }

    static func offer(presented: Bool, available: Bool) -> NativeClickContract {
        NativeClickContract(
            routeFamily: pointerFamily, delivery: .windowDirected,
            admission: !available ? .unavailable : presented ? .ready : .preparationRequired,
            reason: available ? nil : "Window-directed mouse delivery is unavailable for the menu.",
            preparationOptions: available && !presented ? ["background"] : [])
    }
}
