// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY: recheck the fixed native target after the real desktop-lease suspension.
@MainActor enum CheckNativeResourceBoundaryPass {
    static func run(_ resolved: NativeResourceTarget, mode: String, access: NativeResourceAccess) throws -> [String:
        Any]
    {
        let initial = resolved.initial
        // Read admission has no desktop lease or suspension. Resolution just
        // validated this binding, and each observation checks its own live scope.
        if mode == "read" { return initial }
        if resolved.globalInput || resolved.runningApplication || resolved.heldDragCleanup { return initial }
        if let popup = resolved.presentedPopupPress {
            try popup.requireCurrent(initial)
            return initial
        }
        if !resolved.visual, !resolved.installation, !resolved.discovery,
            try access.scopes.confirmsResourceRoot(initial)
        {
            return initial
        }
        return resolved.installation
            ? try access.directory.installation(initial).wire
            : resolved.discovery
                ? initial
                : resolved.visual
                    ? try access.scopes.inputBinding(initial).wire
                    : resolved.windowScope
                        ? try access.scopes.inputScope(initial).wire
                        : try access.scopes.target(initial).scope.wire
    }
}
