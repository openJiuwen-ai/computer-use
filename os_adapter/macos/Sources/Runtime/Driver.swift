// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import CoreGraphics

@MainActor final class Driver {
    private let session = UUID().uuidString
    private let wireVersion = 6
    private var handshaken = false
    private lazy var native = NativeExecution(
        state: state, session: session, cancelActive: { [weak self] in self?.requests.cancelActive() },
        cancelForSharingStop: { [weak self] in self?.requests.cancelActive(.sharingStopped) })
    private let ledger = RequestLedger()
    private var activeID: Int64?
    private let requests = RequestLifetime()
    private let state: NativeDesktopState
    private var closePickerSetup: (@MainActor () async -> Void)?

    init(pickerOnly: Bool = false) {
        state = NativeDesktopState(sharing: WindowSharing(pickerOnly: pickerOnly))
    }

    func preparePickerCapture(_ setup: PickerCaptureStartup) {
        guard !NativeIsolatedDesktop.isConfigured, setup.enabled, !setup.windows.isEmpty, closePickerSetup == nil else { return }
        if #available(macOS 15.2, *) {
            let picker = PickerCaptureSetup(sharing: state.sharing)
            closePickerSetup = { await picker.close() }
            picker.begin(setup.windows)
        } else {
            diagnose(["kind": "picker_setup", "status": "failed", "reason": "exact window selection requires macOS 15.2"])
        }
    }

    static func permissionStatus() -> [String: Any] {
        return [
            "accessibility": AXIsProcessTrusted(), "screenCapture": CGPreflightScreenCaptureAccess(),
            "input": CGPreflightPostEventAccess(), "executable": Bundle.main.executablePath ?? CommandLine.arguments[0]
        ]
    }

    func shutdown(code: Int32) {
        guard !requests.stopping else { return }
        let operation = requests.cancel()
        // Release a session-owned pair immediately, even while a read/capture
        // is still unwinding. shutdown below awaits its delivery settling.
        native.cancel()
        // Decoration has no input cleanup responsibilities. Remove it as soon
        // as the connection ends, even while native input is still unwinding.
        native.preview.stop()
        state.pointer.shutdown()
        Task { @MainActor in
            await operation?.value
            await closePickerSetup?()
            closePickerSetup = nil
            await native.shutdown()
            diagnose(["kind": "driver_shutdown", "time": ProcessInfo.processInfo.systemUptime, "code": code])
            exit(code)
        }
    }

    private func send(_ id: Int64, _ data: Data, remember: Bool) throws {
        if remember { ledger.finish(id: id, response: data) }
        try FileHandle.standardOutput.write(contentsOf: data)
    }

    private func reply(_ id: Int64, _ payload: [String: Any], remember: Bool = false) {
        do {
            var value = payload.merging(["version": wireVersion, "session": session, "id": id]) { _, envelope in envelope }
            // Generation state is independent of the original request's effects and cleanup.
            if NativeIsolatedDesktop.isRevoked { value["isolatedDesktopRevoked"] = true }
            var data = try JSONSerialization.data(withJSONObject: value, options: [.sortedKeys, .fragmentsAllowed])
            data.append(10)
            try send(id, data, remember: remember)
        } catch { shutdown(code: 1) }
    }

    private func reply(_ id: Int64, observation: NativeObservationEncoding.Publication) {
        do {
            let line = NativeMetrics.measureDiagnostic(.observationLineEncoding) {
                NativeObservationLine.encode(observation, id: id, session: session, version: wireVersion)
            }
            if let line {
                try send(id, line, remember: true)
            } else {
                NativeMetrics.measureDiagnostic(.observationFallbackReply) {
                    reply(id, ["result": observation.record()], remember: true)
                }
            }
        } catch { shutdown(code: 1) }
    }

    private func failure(
        _ code: String, target: String = "request", effect: String = "none", detail: String, next: String,
        context: [String: Any]? = nil
    ) -> [String: Any] {
        var failure: [String: Any] = ["code": code, "target": target, "effect": effect, "detail": detail, "next": next]
        if let context { failure["context"] = context }
        return ["error": failure]
    }

    func receive(_ data: Data) {
        guard !requests.stopping else { return }
        var incomingID: Int64?
        do {
            guard !data.starts(with: [0xef, 0xbb, 0xbf]), String(data: data, encoding: .utf8) != nil,
                let raw = try JSONSerialization.jsonObject(with: data) as? [String: Any]
            else { throw DriverError("invalid UTF-8 or JSON object") }
            if raw.keys.contains("preview") {
                if !NativeIsolatedDesktop.isConfigured, handshaken,
                   raw["session"] as? String == session, raw["version"] as? Int == wireVersion {
                    native.preview.configure(raw["preview"], directory: native.directory, sharing: state.sharing)
                }
                return
            }
            // Cancellation is a one-way control frame. The original request
            // receives its terminal reply only after input cleanup has unwound.
            if raw["cancel"] != nil {
                _ = try object(raw, keys: ["version", "session", "cancel"])
                guard try number(raw["version"], label: "version") == Double(wireVersion), handshaken,
                    try string(raw["session"], label: "session") == session
                else { throw DriverError("invalid cancellation session") }
                let n = try number(raw["cancel"], label: "cancel")
                guard n > 0, n <= 9_007_199_254_740_991, n.rounded() == n else {
                    throw DriverError("invalid cancellation id")
                }
                if activeID == Int64(n) {
                    requests.cancelActive(.caller)
                    native.cancel()
                }
                return
            }
            let n = try number(raw["id"], label: "id")
            guard n >= 0, n <= 9_007_199_254_740_991, n.rounded() == n else { throw DriverError("invalid id") }
            let id = Int64(n)
            incomingID = id
            let requestedVersion = try number(raw["version"], label: "version")
            guard requestedVersion == Double(wireVersion) else {
                reply(
                    id,
                    failure(
                        "version_mismatch", detail: "this macOS driver requires protocol 6",
                        next: "update the SDK and native backend together; legacy commands are not supported"))
                return
            }
            if id == 0 {
                guard !handshaken else {
                    throw DriverError("hello has already completed for this connection", code: .invalidRequest)
                }
                _ = try object(raw, keys: ["version", "id", "method", "params"])
                guard try string(raw["method"], label: "method") == "hello" else {
                    throw DriverError("id 0 is reserved for hello")
                }
                let params = try object(raw["params"], keys: ["globalInputAllowed"])
                let globalInputAllowed = try boolean(params["globalInputAllowed"], label: "globalInputAllowed")
                let isolated: [String: Any]
                do { isolated = try NativeIsolatedDesktop.bind() }
                catch {
                    reply(id, failure("desktop_unavailable", detail: String(describing: error),
                                      next: "start the agent desktop in its configured graphical login"))
                    return
                }
                state.configureInputAuthorization(globalInputAllowed: globalInputAllowed)
                handshaken = true
                reply(
                    id,
                    [
                        "result": [
                            "platform": "macos", "globalInputAllowed": globalInputAllowed, "maxTimeoutMs": 120_000,
                            "capabilities": [
                                "cancel", "requestDedup", "desktopCoordination", "nativeOperations",
                                "nativeInputActivityV1", "nativeBoundContracts", "nativeUnitReadinessV2",
                                "nativeAppActivityScopesV1", "nativeClosedActivityHandoffV1", "nativeClickPipelineV1", "nativeClickPipelineV2", "nativeClickPipelineV3", "nativeIntentEvidenceV1", "nativeDirectory", "nativeApplicationPath",
                                "nativeVisualSurfaceQuery", "nativeSurfaceBatch", "nativeVisualSurfaceBatch",
                                "nativeApplicationListing", "nativeApplicationRoots", "nativeApplicationContent",
                                "nativeApplicationLifetime", "nativeWindowCatalogue",
                                "nativeMenuActions",
                                "nativeMenuShortcuts", "nativeCapture", "nativeCaptureKinds", "nativeCaptureRetention",
                                "nativeVisualText",
                                "nativeActionIntentOffersV1", "nativeWindowRaiseEvidenceV1", "nativePostwriteForegroundReturn",
                                "nativeGlobalInput", "nativePointLocation", "nativeGlobalInputIntentsV1", "nativeGlobalWindowClickV1",
                                "nativeGlobalInput:click", "nativeGlobalInput:scroll", "nativeGlobalInput:drag",
                                "nativeGlobalInput:key", "nativeGlobalInput:insert", "nativeGlobalInput:paste",
                                "nativeGlobalInput:drag_begin", "nativeGlobalInput:drag_move", "nativeGlobalInput:drag_end",
                                "nativeWindowReadVisibility", "nativeBackgroundApplicationReopen",
                                "nativeAppChangeEvents",
                                "nativeQueryActionProfile", "nativeFocusedReadV1", "nativePreservedWindowReadRefresh",
                                "nativeResultRowSettling",
                                "nativeRelations", "nativeNodePages", "nativeNodeDepthBudget", "nativeRelationPages",
                                "nativeOptionalObservationBudgetV1",
                                "nativeCapturedText", "nativeParameterizedText", "nativeRawNodeMetadata",
                                "nativeAttributeCataloguePool",
                                "nativeAXAttributeQueries", "nativeActionIntents", "nativeWindowScope",
                                "nativeWindowCloseBinding", "nativeWindowCloseRecovery",
                                "nativeKeyboardIntents", "nativeApplicationCommand", "nativeTextInput",
                                "nativeActuators", "nativeTextReplacement",
                                "nativeSelectedText", "nativeEditorPreparation", "nativePointer",
                                "nativeElementPointer", "nativeElementScroll", "nativeScrollAnchor",
                                "nativeScrollAncestorAnchor", "nativeSelectionBasis",
                                "nativeControlParts", "nativeTableFacts", "nativeBusyFacts", "nativeVirtualFocus",
                                "nativeFocusMembers", "nativeFocusScopes", "nativeCurrentReceiver",
                                "nativeAdvertisedFields", "nativeFollowRelations", "nativeLaunch", "nativeScroll"
                            ] + (NativeIsolatedDesktop.isConfigured ? ["nativeIsolatedDesktopV1"]
                                 : ["nativeWindowPreviewV1"] + (state.sharing.pickerOnly ? [] : ["nativeApplicationPreviewV1"]))
                        ].merging(isolated) { _, value in value }
                    ])
                return
            }
            _ = try object(raw, keys: ["version", "session", "id", "method", "params", "timeoutMs"])
            guard handshaken, try string(raw["session"], label: "session") == session else {
                reply(
                    id,
                    failure(
                        "session_mismatch", detail: "request does not belong to this live session",
                        next: "perform hello and obtain fresh observations; do not replay an old action"))
                return
            }
            let timeout = try number(raw["timeoutMs"], label: "timeoutMs")
            guard (1...120_000).contains(timeout), timeout.rounded() == timeout else {
                throw DriverError("timeoutMs must be an integer in 1...120000")
            }
            let method = try string(raw["method"], label: "method")
            if ["inspect", "capture", "locatePoint"].contains(method) {
                // Cached observations also belong to this login. A cached write
                // receipt still describes an event submitted before a disconnect.
                do { try NativeIsolatedDesktop.requireCurrent() }
                catch {
                    reply(id, failure("desktop_unavailable", detail: String(describing: error),
                                      next: "reconnect to the configured agent desktop"))
                    return
                }
            }
            let canonical = try JSONSerialization.data(
                withJSONObject: raw, options: [.sortedKeys, .withoutEscapingSlashes])
            switch ledger.begin(id: id, request: canonical) {
            case .replay(let cached):
                do { try FileHandle.standardOutput.write(contentsOf: cached) } catch { shutdown(code: 1) }
                return
            case .inProgress:
                reply(
                    id,
                    failure(
                        "in_progress", effect: "possible",
                        detail: "this request is already executing; no duplicate was dispatched",
                        next: "wait for its terminal response"))
                return
            case .expired:
                reply(
                    id,
                    failure(
                        "request_expired", effect: "possible",
                        detail: """
                            request id is below the session high-water mark and its result is no longer \
                            retained; no duplicate was dispatched
                            """, next: "observe the current state; do not replay the action with a new id"))
                return
            case .conflict:
                reply(
                    id,
                    failure(
                        "request_conflict",
                        detail: "this request id was already used with different content; no new action was dispatched",
                        next: "inspect the original request and current state"))
                return
            case .start: break
            }
            if activeID != nil {
                reply(
                    id,
                    failure(
                        "busy", detail: "another request is executing",
                        next: "wait for the active request and its cleanup to finish"), remember: true)
                return
            }
            activeID = id
            let deadline = ProcessInfo.processInfo.systemUptime + timeout / 1000
            _ = requests.start(timeoutMs: Int(timeout), onTimeout: {
                // An RPC timeout must not close a different completed click
                // awaiting postwrite observation and foreground restoration.
                self.native.drags.stop()
            }) {
                await self.perform(raw, id: id, deadline: deadline)
            }
        } catch {
            if let id = incomingID {
                reply(
                    id,
                    failure(
                        "invalid_request", detail: String(describing: error),
                        next: "correct the protocol envelope before sending any action"))
            } else {
                diagnose("protocol: \(error)")
                shutdown(code: 1)
            }
        }
    }

    private func perform(_ raw: [String: Any], id: Int64, deadline: TimeInterval) async {
        let metrics = NativeMetrics()
        await RequestDiagnostics.$id.withValue(id) {
            await RequestDiagnostics.$metrics.withValue(metrics) {
                await RequestDiagnostics.$deadline.withValue(deadline) {
                    await RequestDiagnostics.$lifetime.withValue(requests) {
                        await performWithinBudget(raw, id: id, deadline: deadline)
                    }
                }
            }
        }
    }

    private func performWithinBudget(_ raw: [String: Any], id: Int64, deadline: TimeInterval) async {
        defer {
            activeID = nil
        }
        state.beginRequest()
        let method = raw["method"] as? String ?? "request"
        var status = "ok"
        defer {
            if let metrics = RequestDiagnostics.metrics?.finish(method: method, status: status) { diagnose(metrics) }
        }
        do {
            try RequestDiagnostics.checkCancellation()
            if method != "finish" && method != "endActivityScope" { try NativeIsolatedDesktop.requireCurrent() }
            // Native units own their availability checks. A session never
            // enters the retired high-level read/input strategy, and finish
            // remains callable to release resources when desktop access is lost.
            try DriverPipeline.validate(method)
            let remaining = max(1, Int((deadline - ProcessInfo.processInfo.systemUptime) * 1000))
            let result = try await native.perform(method, raw["params"], timeoutMs: remaining)
            // A collection can suspend across logout, lock or a console handoff.
            // Release resources and deliver completed write receipts independently.
            if ["inspect", "capture", "locatePoint"].contains(method) { try NativeIsolatedDesktop.requireCurrent() }
            // A returned execute receipt may still describe failure. Metrics
            // report that failure, never an application-effect confirmation.
            if case .fields(let fields) = result,
                fields["errorCode"] is String || (fields["cleanup"] as? String).map({ $0 != "complete" }) == true
            {
                status = "error"
            }
            if !requests.stopping {
                switch result {
                case .fields(let fields): reply(id, ["result": fields], remember: true)
                case .observation(let observation): reply(id, observation: observation)
                }
            }

        } catch {
            status = "error"
            // The connection may already be closed. Cleanup in the operation
            // must finish without writing another response or restarting work.
            guard !requests.stopping else { return }
            // Keep facts and recovery separate on the wire. Application labels
            // may contain arbitrary prose, including "Effect:" and "Next:".
            let projected = Self.requestFailure(
                error, cancellation: requests.cancellation, effectPossible: state.effectPossible, method: method)
            reply(
                id,
                failure(
                    projected.code, target: "native request", effect: projected.effect.rawValue,
                    detail: projected.detail, next: projected.next), remember: true)
        }
    }

    static func requestFailure(
        _ error: Error, cancellation: RequestLifetime.Cancellation?, effectPossible: Bool, method: String? = nil
    ) -> (code: String, effect: FailureEffect, detail: String, next: String) {
        let cause = cancellation?.reportedFailure(error) ?? error
        let classified = cause as? DriverError
        let captureRefused = cause is WindowCaptureRefused || classified?.captureAccessUnavailable == true
        let code = (cause as? ClassifiedFailure)?.code ?? .executionFailed
        // A later validation failure cannot erase earlier preparation or input.
        let effect = (classified?.effect ?? .none).including(effectPossible ? .possible : .none)
        let failureCode = switch (method, captureRefused) {
        case ("capture", true): "capture_access_unavailable"
        default: cause is RequestDeadlineExceeded ? "deadline_exceeded" : code.rawValue
        }
        return (cancellation?.wireCode ?? failureCode, effect, String(describing: cause),
                classified?.next ?? code.next)
    }
}
