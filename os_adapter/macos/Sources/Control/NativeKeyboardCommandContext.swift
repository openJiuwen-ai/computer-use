// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// AppKit command context can be stricter than ordinary text reception.
/// Remote view services may require foreground for their own window commands.
@MainActor enum NativeKeyboardCommandContext {
    static func isViewService(_ recipient: NativeKeyboardRecipient?) -> Bool {
        if case .viewService = recipient?.remoteRoute { return true }
        return false
    }

    /// An attached service may own the panel body before focus is installed.
    /// This query only qualifies preparation. Dispatch still resolves the
    /// actual focus and validates the native endpoint independently.
    static func coldService(
        window: AXUIElement, mapping: WindowGeometry.WindowMapping,
        children: (AXUIElement) -> [AXUIElement]? = { AXAccess.elements($0, kAXChildrenAttribute, limit: 16) },
        role: (AXUIElement) -> String? = { AXAccess.read($0, kAXRoleAttribute).value as? String },
        subrole: (AXUIElement) -> String? = { AXAccess.read($0, kAXSubroleAttribute).value as? String },
        query: NativeKeyboardRecipient.Queries = .init()
    ) throws -> Bool {
        let kind = role(window)
        guard kind == kAXSheetRole || (kind == kAXWindowRole && subrole(window) == kAXDialogSubrole),
            let children = children(window), children.count <= 16
        else { return false }
        var service: NativeProcessIdentity?
        for child in children {
            try RequestDiagnostics.checkCancellation()
            guard let actual = query.actualPID(child), actual != mapping.pid, query.belongs(child, mapping),
                let endpoint = try query.endpoint(child), endpoint.kind == .prohibitedApplication,
                endpoint.pid != mapping.pid, let process = query.process(endpoint.pid)
            else { continue }
            if let area = query.webArea(child, mapping, actual),
                KeyboardEventRoute.resolve(
                    hostWindow: mapping.id, focusWindow: query.windowID(child),
                    webAreaWindow: query.windowID(area), hasHostedWebArea: true) == .host
            { continue }
            guard service == nil || service == process else { return false }
            service = process
        }
        try RequestDiagnostics.checkCancellation()
        return service != nil
    }

}
