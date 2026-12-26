// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Protocol v6 endpoint. Operation lifetime is independent of request lifetime;
/// native units never select alternative input routes on behalf of Python.
@MainActor final class NativeExecution: NativeContractAccess {
    let session: String
    let state: NativeDesktopState
    let cancelActive: () -> Void
    let preview = WindowPreviewStream()
    let drags = NativeDragSession()
    var current: NativeOperation?
    var pointerActivity: NativePointerActivity.Operation?
    var retained = [String: NativeOperation]()
    var order = [String]()
    var contracts = [String: [NativePrimitiveContract]]()
    var selections = [String: NativeSelectionBasis]()
    private var foregroundContinuation: (owner: NativeForegroundResponsibility, target: [String: Any])?
    lazy var directory = NativeDirectory(state: state, session: session)
    lazy var captures = NativeCapture(directory: directory, sharing: state.sharing)
    var hasUnfinishedOperation: Bool { blocksNewOperation("write") }

    private func blocksNewOperation(_ mode: String) -> Bool {
        if retained.values.contains(where: { $0.state == .observingClick }), mode != "read" { return true }
        return current.map {
            ($0.state != .closed && $0.state != .observingClick) || $0.cleanup != "complete"
        } ?? false
    }

    private func stopObservingClicks(_ reason: String) {
        for operation in retained.values where [.observingClick, .returningForeground].contains(operation.state) {
            operation.stop(reason)
        }
    }

    init(
        state: NativeDesktopState, session: String, cancelActive: @escaping () -> Void,
        cancelForSharingStop: @escaping () -> Void
    ) {
        self.state = state
        self.session = session
        self.cancelActive = cancelActive
        state.sharing.onPreviewStreamEnded = { [weak self] stream in self?.preview.sourceEnded(stream) }
        state.sharing.onUserStop = { [weak self] in
            guard let self else { return }
            self.preview.stop(clearing: true)
            FrameStreamHost.shared.revoke()
            self.state.pointer.stop()
            self.state.appObserver.stop()
            SyntheticFocusCoordinator.shared.invalidatePreparation()
            NativeWindowTrackingRegion.shared.stop()
            cancelForSharingStop()
            // A public operation can own the desktop between individual RPCs.
            // Its own lifetime still has to unwind when capture is revoked.
            current?.stopForSharingRevocation()
            stopObservingClicks("sharing_stopped")
            discardForegroundContinuation()
        }
    }

    func cancel() {
        drags.stop()
        current?.stop("cancelled")
        stopObservingClicks("cancelled")
    }
    func shutdown() async {
        await FrameStreamHost.shared.stop()
        preview.stop()
        current?.stop("connection_closed")
        stopObservingClicks("connection_closed")
        // A click may be unwinding its own helper independently of the
        // in-flight read. Do not exit until that cancellation has settled.
        for task in retained.values.compactMap(\.observedReturnTask) { await task.value }
        await drags.finish(reason: .connectionClosed)
        discardForegroundContinuation()
        state.pointer.stop()
        NativeWindowTrackingRegion.shared.stop()
        state.appObserver.stop()
        // A live capture can expose its own panel in the target. Finish the
        // already-requested shutdown before rechecking its remaining windows.
        let capturedWindows = state.sharing.startedWindowIDs
        await state.sharing.stop()
        await SyntheticFocusCoordinator.shared.stop(afterStoppingCaptureOf: capturedWindows)
    }

    lazy var scopes = NativeScopeResolver(
        session: session, applications: state.applications, appSelections: state.appSelections, sharing: state.sharing,
        desktop: { [state] in state.desktop }, directory: directory, captures: captures, pointer: state.pointer)

    func primitiveContracts(_ token: String) -> [NativePrimitiveContract] { contracts[token] ?? [] }
    func replacePrimitiveContracts(_ token: String, _ values: [NativePrimitiveContract]) { contracts[token] = values }
    func selectionBasis(_ token: String) -> NativeSelectionBasis { selections[token]! }

    var queryAccess: NativeQueryAccess {
        NativeQueryAccess(
            session: session, scopes: scopes, units: scopes, captures: captures, desktop: { [state] in state.desktop },
            objects: state.applications, directory: directory, accessibilityActivation: state.accessibilityActivation,
            sharing: state.sharing, contracts: self)
    }
    var controlAccess: NativeControlAccess {
        NativeControlAccess(
            scopes: scopes, units: scopes, captures: captures, desktop: { [state] in state.desktop },
            objects: state.applications, accessibilityActivation: state.accessibilityActivation,
            sharing: state.sharing, contracts: self, drags: drags, recordEffect: state.recordEffect,
            windowReads: state.applications.chromiumWindowReads,
            observeField: state.appObserver.observeField,
            waitAfterLatestChange: state.appObserver.waitAfterLatestChange)
    }
    var launchAccess: NativeLaunchAccess {
        NativeLaunchAccess(
            sharing: state.sharing, directory: directory, contracts: self, discovery: state.discovery,
            recordEffect: state.recordEffect)
    }
    var resourceAccess: NativeResourceAccess {
        NativeResourceAccess(
            directory: directory, scopes: scopes, sharing: state.sharing, objects: state.applications, drags: drags,
            blocksNewOperation: { [weak self] in self?.blocksNewOperation($0) ?? false },
            register: registerNativeResourceScope, cancelActive: cancelActive)
    }

    func operation(_ value: Any?) throws -> NativeOperation {
        let token = try string(value, label: "operation")
        guard let operation = retained[token] else { throw DriverError("native operation expired", code: .staleTarget) }
        return operation
    }

    func registerNativeResourceScope(
        _ op: NativeOperation, selection: NativeSelectionBasis, mode: String, intent: String
    ) {
        if op.request.globalInput || mode == "write" && (intent == "focus" || op.request.isApplicationLifecycle) {
            discardForegroundContinuation() // Local bookkeeping only; global input gains no query or gate.
        } else if mode == "write" {
            var continuationTarget = op.target
            if let retained = foregroundContinuation {
                foregroundContinuation = nil
                if !directory.sameInteraction(retained.target, op.target) || !op.inheritForeground(retained.owner) {
                    retained.owner.stop()
                } else { continuationTarget = retained.target }
            }
            op.onForegroundClose = { [weak self] owner, success in
                guard let self, success, owner.suspend() else { return false }
                self.foregroundContinuation = (owner, continuationTarget)
                return true
            }
        }
        let activity = mode == "write" && !op.request.isApplicationLifecycle
            ? state.pointer.begin(op.request.kind, parameters: op.request.parameters, global: op.request.globalInput) : nil
        pointerActivity = activity
        let use = op.activityUse
        op.onClose = { [weak self] success in
            if let use { SyntheticFocusCoordinator.shared.finish(use) }
            // A normal per-method finish (including a screenshot read) does
            // not end the gesture. Capture revocation does not revoke direct
            // global input; operation expiry/cancellation still releases it.
            self?.drags.operationClosed(success: success, reason: op.stopReason)
            activity?.finish(success: success)
        }
        current = op
        retained[op.token] = op
        order.append(op.token)
        contracts[op.token] = []
        selections[op.token] = selection
        while order.count > 8, let index = order.firstIndex(where: { retained[$0]?.state == .closed }) {
            let token = order.remove(at: index)
            retained.removeValue(forKey: token)
            contracts.removeValue(forKey: token)
            selections.removeValue(forKey: token)
        }
    }

    func perform(_ method: String, _ raw: Any?, timeoutMs: Int) async throws -> NativeCommandResult {
        let token = (raw as? [String: Any])?["operation"] as? String
        let activity = token == current?.token ? pointerActivity : nil
        return try await NativeInputAuthorization.$globalInputAllowed.withValue(state.globalInputAllowed) {
            try await NativeInputAuthorization.$globalInputRequested.withValue(
                token != nil && token == current?.token && current?.request.globalInput == true
            ) {
              try await NativePointerActivity.$current.withValue(activity) {
                do {
                    return try await DriverPipeline.perform(
                        method, raw, timeoutMs: timeoutMs, operation: self.operation, resource: self.resourceAccess,
                        query: self.queryAccess, control: self.controlAccess, launch: self.launchAccess)
                } catch {
                    activity?.recordOutcome(success: false)
                    throw error
                }
              }
            }
        }
    }

    private func discardForegroundContinuation() {
        foregroundContinuation?.owner.stop()
        foregroundContinuation = nil
    }
}
