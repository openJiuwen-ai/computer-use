// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY/RESOURCE: resolve and retain before the original desktop lease; admission has not occurred on failure.
@MainActor enum ResolveNativeResourceTargetPass {
    static func run(_ begin: NativeBeginRequest, access: NativeResourceAccess) throws -> NativeResourceTarget {
        let p = begin.value, mode = begin.mode, intent = begin.intent.kind
        if intent == "drag_end", !begin.intent.globalInput {
            // Releasing an already-owned pair must not depend on a still-live
            // screenshot, AX element or window. Session admission below checks
            // the immutable gesture and application/window owner before cleanup.
            let target = try NativeTarget(p["target"])
            try access.scopes.requireSession(target.session)
            _ = try NativeDragSession.Scope(globalInput: false, target: target.wire)
            return NativeResourceTarget(
                initial: target.wire, releaseNode: {}, installation: false, discovery: false,
                visual: false, windowScope: false, heldDragCleanup: true)
        }
        if intent == "reopen" {
            let target = try nativeOperationTarget(p["target"], application: true)
            let session = try string(target["session"], label: "session")
            try access.scopes.requireSession(session)
            guard let id = target["application"] as? String, ApplicationInstances<NSRunningApplication>.isInstanceSelector(id) else {
                throw DriverError("application reopen requires an observed running instance", code: .invalidRequest)
            }
            // The reopen unit resolves this exact process under the desktop write lease.
            return NativeResourceTarget(
                initial: target, releaseNode: {}, installation: false, discovery: false,
                visual: false, windowScope: false, runningApplication: true)
        }
        if NativeGlobalTarget.isGlobal(p["target"]) {
            let scope = try NativeGlobalTarget(p["target"])
            try access.scopes.requireSession(scope.session)
            return NativeResourceTarget(
                initial: scope.wire, releaseNode: {}, installation: false, discovery: false,
                visual: false, windowScope: false, globalInput: true)
        }
        let installation = intent == "launch" ? try access.directory.installation(p["target"]) : nil
        let discovery = installation == nil ? try access.scopes.directoryTarget(p["target"]) : nil
        let visualTarget = (p["target"] as? [String: Any]).flatMap { $0["capture"] is String ? $0 : nil }
        let visual = visualTarget != nil
        let windowScope =
            installation == nil && discovery == nil && !visual && (p["target"] as? [String: Any])?["node"] is NSNull
        let initial: [String: Any]
        let releaseNode: () -> Void
        if let installation {
            try access.sharing.checkAvailable()
            initial = installation.wire
            releaseNode = {}
        } else if let discovery {
            guard mode == "read" else {
                throw DriverError("unbound discovery cannot authorize input", code: .invalidRequest)
            }
            initial = discovery
            releaseNode = {}
        } else if let visualTarget {
            if mode == "write", intent == "key" {
                _ = try NativeWindowPointKey(begin.intent.parameters)
            } else if mode != "write" || (NativePointerIntent.Kind(rawValue: intent) == nil
                    && !["drag_begin", "drag_move"].contains(intent)) {
                throw DriverError("window image input requires a point gesture or a positioned key", code: .invalidRequest)
            }
            try access.sharing.checkAvailable()
            initial = intent == "key" ? try access.scopes.retainedImageKey(visualTarget)
                : try access.scopes.inputBinding(visualTarget).wire
            releaseNode = {}
        } else if windowScope {
            try access.sharing.checkAvailable()
            if mode == "read" {
                initial = try access.scopes.readScope(p["target"]).wire
            } else if let retained = try access.scopes.retainedRootTarget(p["target"]) {
                initial = retained
            } else {
                initial = try access.scopes.inputScope(p["target"], canonicalize: true).wire
            }
            releaseNode = {}
        } else {
            try access.sharing.checkAvailable()
            if begin.clickContract != nil, begin.intent.isPlainAddressedClick, !begin.intent.windowCloseControl,
                let popup = try access.scopes.presentedPopupPress(p["target"])
            {
                guard let node = popup.binding["node"] as? String, let retained = access.objects.retainNode(node) else {
                    throw DriverError("operation target expired before retention", code: .staleTarget)
                }
                return NativeResourceTarget(
                    initial: popup.binding, releaseNode: retained, installation: false, discovery: false,
                    visual: false, windowScope: false, presentedPopupPress: popup)
            }
            let resolved: (wire: [String: Any], node: String)
            if mode == "read" {
                resolved = try access.scopes.observationTarget(p["target"])
            } else if let retained = try access.scopes.retainedRootTarget(p["target"]),
                let node = retained["node"] as? String
            {
                resolved = (retained, node)
            } else {
                let input = try access.scopes.target(p["target"], canonicalize: true)
                resolved = (input.scope.wire, input.node)
            }
            guard let retained = access.objects.retainNode(resolved.node) else {
                throw DriverError("operation target expired before retention", code: .staleTarget)
            }
            initial = resolved.wire
            releaseNode = retained
        }
        return NativeResourceTarget(
            initial: initial, releaseNode: releaseNode, installation: installation != nil, discovery: discovery != nil,
            visual: visual, windowScope: windowScope)

    }
}
