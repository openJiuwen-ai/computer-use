// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Lifecycle service: resources are transferred once to NativeOperation, which
/// alone releases them. No new retry, worker or operation state is introduced.
@MainActor enum NativeResourceScope {
    static func prepareAndCheck(
        _ begin: NativeBeginRequest, resolved: NativeResourceTarget, access: NativeResourceAccess
    ) throws -> [String: Any] {
        // A delivered image can bind a typed window without opting its owner
        // into AX. Preserve that first opt-in under the desktop lease, before
        // resolving the live receiver and modal graph.
        if begin.mode == "write", resolved.windowScope, !begin.intent.globalInput, begin.intent.kind == "key",
            let key = begin.intent.parameters["key"] as? String, !key.contains("+"),
            let retained = try access.scopes.retainedRootTarget(begin.value["target"]),
            let scope = retained["surface"] as? String
        {
            try access.directory.prepareWindowKeyProvider(scope)
        }
        return try CheckNativeResourceBoundaryPass.run(resolved, mode: begin.mode, access: access)
    }

    static func begin(_ raw: Any?, timeoutMs: Int, access: NativeResourceAccess) async throws -> [String: Any] {
        let begin = try NativeBeginRequest(raw)
        guard !access.blocksNewOperation(begin.mode) else {
            throw DriverError("another native operation owns the desktop", code: .invalidRequest)
        }
        let mode = begin.mode, request = begin.intent, intent = request.kind
        if request.globalInput { RequestDiagnostics.lifetime?.preserveGlobalInputOnSharingStop() }
        let budgetStart = ProcessInfo.processInfo.systemUptime
        // Subscribe before waiting for the desktop. A switch out and back
        // while this request waits still invalidates this particular write.
        let scope = begin.activityScope ?? ""
        let directedWrite = mode == "write" && !request.globalInput && intent != "reopen" && intent != "drag_end"
        let epoch = directedWrite ? try SyntheticFocusCoordinator.shared.admissionEpoch(scope, for: request) : nil
        let resolved = try ResolveNativeResourceTargetPass.run(begin, access: access)
        let releaseNode = resolved.releaseNode
        var admitted = false
        defer { if !admitted { releaseNode() } }
        let borrowed = try access.drags.admit(
            kind: intent, parameters: request.parameters, globalInput: request.globalInput, writable: mode == "write",
            target: resolved.initial)
        var lease = mode == "write" && !borrowed ? try await DesktopLease.acquire() : nil
        do {
            let binding = try prepareAndCheck(begin, resolved: resolved, access: access)
            // Arm before any preparation/input. The returned read suffix can
            // consume events from the write-to-observation gap without an RPC.
            let appChange = mode == "write" && !resolved.globalInput && !resolved.heldDragCleanup
                ? try access.directory.appChangeBaseline(binding) : nil
            let remaining = timeoutMs - Int((ProcessInfo.processInfo.systemUptime - budgetStart) * 1000)
            guard remaining > 0 else { throw RequestDeadlineExceeded() }
            let selection = NativeSelectionBasis(access: access.objects)
            let op = NativeOperation(
                timeoutMs: remaining, writable: mode == "write", intent: request, target: binding,
                clickContract: begin.clickContract, intentEvidence: begin.intentEvidence,
                actionIntentOffers: begin.actionIntentOffers,
                presentedPopupPress: resolved.presentedPopupPress,
                appChangeBaseline: appChange,
                sampleAppChange: { [directory = access.directory] in
                    guard let appChange else { return nil }
                    return directory.latestAppChange(appChange)
                },
                release: {
                    selection.clear()
                    releaseNode()
                    lease?.release()
                }, cancelActive: access.cancelActive,
                transferDesktop: {
                    let value = lease
                    lease = nil
                    return value
                })
            if directedWrite { try op.beginActivity(scope, since: epoch) }
            access.register(op, selection, mode, intent)
            admitted = true
            var replyRemaining = remaining
            var windowVisibilityPrepared = false
            if request.windowVisibility,
                let surface = try? access.scopes.observationSurface(binding),
                let native = surface.native
            {
                do {
                    let visibility = try await access.sharing.prepareWindowVisibility(
                        native.mapping, owner: surface.owner, purpose: .read(op.token),
                        requiresVisibility: { deadline in
                            try NativeWindowWebContent.isLocalWebContent(
                                in: surface.element, owner: surface.owner.processIdentifier,
                                until: deadline, includeDocumentHost: true)
                        },
                        onUnconfirmedStop: { lease in
                            if op.state == .active { op.observationVisibility = lease }
                        })
                    do {
                        try op.check(write: false)
                        try RequestDiagnostics.checkCancellation()
                    } catch {
                        await visibility?.stop()
                        throw error
                    }
                    if let visibility {
                        op.observationVisibility = visibility
                        windowVisibilityPrepared = visibility.isActive
                    }
                    replyRemaining = max(1, Int((op.deadline - ProcessInfo.processInfo.systemUptime) * 1000))
                } catch {
                    op.stop("read visibility preparation ended")
                    throw error
                }
            }
            // Only a known window with an existing sharing stream can overlap
            // its next catalogue with this joint tree-and-pixels read.
            if request.windowCaptureCatalogue, CaptureServiceChannel.isAvailable, !access.sharing.pickerOnly,
                let name = binding["surface"] as? String, let surface = access.directory.surface(name),
                surface.window == binding["rootWindow"] as? String, let native = surface.native,
                access.sharing.startedWindowIDs.contains(native.mapping.id),
                (try? access.scopes.observationSurface(binding)) != nil
            {
                op.windowCatalogue = WindowCataloguePreparation(process: native.process, window: native.mapping.id) {
                    try await MediaWindow.windows(of: native.application, streaming: native.mapping.id)
                }
            }
            var result: [String: Any] = ["operation": op.token, "target": binding, "remainingMs": replyRemaining]
            if request.windowVisibility { result["windowVisibilityPrepared"] = windowVisibilityPrepared }
            if begin.actionIntentOffers { result["actionIntentOffers"] = "v1" }
            if begin.intentEvidence { result["intentEvidence"] = "v1" }
            if let version = begin.clickContract { result["clickContract"] = version }
            if mode == "write" { result["appChangeBaseline"] = appChange?.wire as Any? ?? NSNull() }
            return result
        } catch {
            lease?.release()
            throw error
        }

    }
    static func finish(_ raw: Any?, operation: (Any?) throws -> NativeOperation,
                       onEffect: @escaping () -> Void) async throws -> [String: Any] {
        let request = raw as? [String: Any]
        let observing = try request?["afterObservation"].map { try boolean($0, label: "afterObservation") }
        let p = try object(raw, keys: observing == nil ? ["operation"] : ["operation", "afterObservation"])
        let op = try operation(p["operation"])
        if let observing, !observing || !op.writable || op.request.globalInput || op.intent != "click" {
            throw DriverError("afterObservation requires an object click", code: .invalidRequest)
        }
        func clickHandoff() -> [String: Any] {
            // A pending return is valid only for a fully released click.
            // An early cleanup failure must stand on its own on the wire.
            guard op.state == .observingClick, op.cleanup == "complete" else { return ["cleanup": op.finish()] }
            return ["cleanup": op.cleanup, "foregroundPending": true]
        }
        if op.state == .observingClick {
            guard observing == true else { throw DriverError("click awaits its foreground return", code: .invalidRequest) }
            return clickHandoff()
        }
        let visibilityStopped = await op.finishObservationVisibility()
        await op.finishPreparedCommandWindow(onEffect: onEffect)
        if observing == true, visibilityStopped, op.observeCompletedClick() {
            if op.clickForegroundScope?.needsReturnDuringObservation == true {
                let deadline = ResolveNativeRequestDeadlinePass.run(op, enclosing: RequestDiagnostics.deadline)
                _ = try await RequestDiagnostics.$deadline.withValue(deadline) {
                    try await op.finishForegroundReturn(onEffect: onEffect, duringObservation: true)
                }
            } else { op.observeForegroundDuringRead() }
            return clickHandoff()
        }
        let cleanup = op.finish()
        // WindowSharing still owns an unconfirmed stream stop. The read itself is closed.
        return ["cleanup": visibilityStopped ? cleanup : "unknown"]
    }
}
