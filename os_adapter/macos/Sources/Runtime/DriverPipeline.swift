// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

enum NativeCommandResult {
    case fields([String: Any])
    case observation(NativeObservationEncoding.Publication)
}

@MainActor enum DriverPipeline {
    static func validate(_ method: String) throws { try ValidateNativeMethodPass.run(method) }
    static func perform(
        _ method: String, _ raw: Any?, timeoutMs: Int, operation: @escaping (Any?) throws -> NativeOperation,
        resource: NativeResourceAccess, query: NativeQueryAccess, control: NativeControlAccess,
        launch: NativeLaunchAccess
    ) async throws -> NativeCommandResult {
        if ["inspect", "capture", "prepareObservation", "reopenApplication", "execute", "finishForegroundReturn"].contains(method) {
            let op = try operation((raw as? [String: Any])?["operation"])
            let deadline = ResolveNativeRequestDeadlinePass.run(op, enclosing: RequestDiagnostics.deadline)
            return try await RequestDiagnostics.$deadline.withValue(deadline) {
                if method == "capture" {
                    let budget = CreateCaptureObservationBudgetPass.run(
                        deadline: deadline, startedAt: ProcessInfo.processInfo.systemUptime)
                    return try await RequestDiagnostics.$observationBudget.withValue(budget) {
                        try await self.performStep(
                            method, raw, timeoutMs: timeoutMs, operation: operation, resource: resource, query: query,
                            control: control, launch: launch)
                    }
                }
                return try await self.performStep(
                    method, raw, timeoutMs: timeoutMs, operation: operation, resource: resource, query: query,
                    control: control, launch: launch)
            }
        }
        return try await performStep(
            method, raw, timeoutMs: timeoutMs, operation: operation, resource: resource, query: query, control: control,
            launch: launch)

    }
    static func performStep(
        _ method: String, _ raw: Any?, timeoutMs: Int, operation: @escaping (Any?) throws -> NativeOperation,
        resource: NativeResourceAccess, query: NativeQueryAccess, control: NativeControlAccess,
        launch: NativeLaunchAccess
    ) async throws -> NativeCommandResult {
        switch method {
        case "frameStream": return try await .fields(FrameStreamHost.shared.request(raw, access: resource))
        case "prepareOpenPanel":
            return try .fields(control.openPanel.prepare(raw, directory: query.directory))
        case "observeOpenPanel":
            return try .fields(control.openPanel.observe(raw))
        case "cancelOpenPanel":
            return try await .fields(control.openPanel.cancel(raw, recordEffect: control.recordEffect))
        case "dragState": return try .fields(resource.drags.state(raw))
        case "compactActivityScope":
            let fields = try object(raw, keys: ["activityScope", "coveredBy"])
            let scope = try NativeApplicationUse.scopeID(fields["activityScope"])
            guard let covered = fields["coveredBy"] as? [String] else { throw DriverError("invalid activity groups", code: .invalidRequest) }
            var groups = [UUID: (holder: UUID, pid: pid_t)]()
            for value in covered {
                let parts = value.split(separator: ":", omittingEmptySubsequences: false)
                guard parts.count == 3, let group = UUID(uuidString: String(parts[0])),
                      let holder = UUID(uuidString: String(parts[1])), let pid = pid_t(parts[2]), pid > 0,
                      groups.updateValue((holder, pid), forKey: group) == nil
                else { throw DriverError("invalid activity group or holder", code: .invalidRequest) }
            }
            return .fields(SyntheticFocusCoordinator.shared.compact(scope, coveredBy: groups))
        case "endActivityScope":
            let fields = try object(raw, keys: ["activityScope"])
            let scope = try NativeApplicationUse.scopeID(fields["activityScope"])
            return await .fields(SyntheticFocusCoordinator.shared.end(scope))
        case "begin": return try await .fields(NativeResourceScope.begin(raw, timeoutMs: timeoutMs, access: resource))
        case "locatePoint": return try .fields(resource.scopes.locatePoint(raw))
        case "capture": return try await .fields(CapturePipeline.collect(
            raw, operation: operation, scopes: resource.scopes))
        case "prepareObservation":
            return try await .fields(NativeObservationPreparation.run(
                raw, operation: operation, resolve: resource.scopes.globalClickTarget, onEffect: control.recordEffect))
        case "reopenApplication":
            return try await .fields(NativeApplicationReopen.run(
                raw, operation: operation, launch: launch))
        case "inspect":
            let kind = ((raw as? [String: Any])?["query"] as? [String: Any])?["kind"] as? String
            if kind == "appChanges" || kind == "waitAppChange" {
                return try await .fields(NativeAppChangePipeline.collect(raw, operation: operation, access: query))
            }
            return try await ReadPipeline.collect(raw, operation: operation, access: query)
        case "execute":
            let op = try operation((raw as? [String: Any])?["operation"])
            return try await NativeApplicationUse.$current.withValue(op.activityUse) {
                try await .fields(ControlPipeline.execute(raw, operation: operation, access: control, launch: launch))
            }
        case "finishForegroundReturn":
            let fields = try object(raw, keys: ["operation"])
            defer { query.directory.responseEvidence.clear() }
            return try await .fields(operation(fields["operation"]).finishForegroundReturn(onEffect: control.recordEffect))
        case "finish": return try await .fields(NativeResourceScope.finish(raw, operation: operation, onEffect: control.recordEffect))
        default: throw DriverError("unknown native operation command", code: .invalidRequest)
        }
    }
}
