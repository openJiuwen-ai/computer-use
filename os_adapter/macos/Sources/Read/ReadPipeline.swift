// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

@MainActor enum ReadPipeline {
    static func collect(_ raw: Any?, operation: (Any?) throws -> NativeOperation, access: NativeQueryAccess) async throws
        -> NativeCommandResult
    {
        let request = try ResolveNativeReadRequestPass.run(raw, operation: operation)
        guard let milliseconds = request.observationBudgetMs else { return try await collect(request, access: access) }
        let started = ProcessInfo.processInfo.systemUptime
        let budget = ObservationBudget(
            deadline: min(request.operation.deadline, RequestDiagnostics.deadline ?? .infinity,
                          started + Double(milliseconds) / 1000), startedAt: started, boundsAXReads: true)
        return try await RequestDiagnostics.$observationBudget.withValue(budget) {
            do {
                let result = try await collect(request, access: access)
                // Optional evidence cannot be used after its allowance. This
                // does not cancel the RPC or stop its independently live scope.
                guard budget.canCollect() else { throw ObservationBudgetExceeded() }
                return result
            } catch {
                try RequestDiagnostics.checkCancellation()
                if error is ObservationBudgetExceeded
                    || !budget.canCollect() && (error as? DriverError)?.code == .observationIncomplete {
                    throw DriverError("optional observation budget exhausted; retain the window's pixels",
                                      code: .observationIncomplete)
                }
                throw error
            }
        }
    }

    private static func collect(_ request: NativeReadRequest, access: NativeQueryAccess) async throws -> NativeCommandResult {
        let p = request.params, op = request.operation
        switch request.query {
        case .launch: return try .fields(CollectLaunchDeclarationPass.run(request, access: access))
        case .applications(let scope):
            return try .fields(CollectApplicationDirectoryPass.run(request, scope: scope, access: access))
        case .windowCatalogue(let appName):
            guard !op.writable, try access.scopes.directoryTarget(request.requested) != nil else {
                throw DriverError("window catalogue requires a session read scope", code: .invalidRequest)
            }
            try access.sharing.checkAvailable()
            let catalogue = try access.directory.windowCatalogue(appName: appName) {
                try access.desktop().windowCatalogue(
                    appName: appName, retainWindow: access.directory.retainDesktopWindow)
            }
            try op.check()
            return .fields(catalogue)
        case .surfaceBatch(let applications, let profile):
            return try await .fields(NativeSurfaceBatchPipeline.collect(
                request, applications: applications, profile: profile, access: access))
        case .capturedText(let ref, let offset, let length):
            return try .fields(ReadCapturedNativeTextPass.run(
                request, ref: ref, offset: offset, length: length, access: access))
        case .surfaces(let application, let profile, let responseWindow):
            return try await .fields(CollectNativeSurfacesPass.run(
                    request, application: application, profile: profile, responseWindow: responseWindow, access: access)
            )
        case .roots(let application, let applicationContent):
            return try .fields(CollectNativeRootsPass.run(
                request, application: application, applicationContent: applicationContent, access: access))
        case .relation(let property, let cursor, let limit):
            try ValidateNativeRelationProfilePass.run(access: access, property: property, cursor: cursor, limit: limit)
            let publication = try NativeNodeQueryPipeline.collect(p["target"], op: op, access: access) { node in
                try access.objects.nativeRelation(
                    node, session: access.session, property: property, cursor: cursor, limit: limit)
            }
            return .observation(publication)
        case .nodes(
            let fields, let nodes, let depth, let childrenPage, let relationPage, let advertisedFields,
            let followRelations, let textContent, let actionDetail, let focusedElement, let shareAttributeCatalogues,
            let preserveWindowReadRefresh, let settleResultRowsMs, let observationBase, let viewport):
            try ValidateNativeNodeProfilePass.run(
                access: access, fields: fields, followRelations: followRelations, relationPage: relationPage)
            let resultRows: NativeResultRowSettling?
            if let settleResultRowsMs, !op.writable, focusedElement, childrenPage == nil, relationPage == nil,
               !preserveWindowReadRefresh
            {
                let deadline = min(
                    op.deadline, RequestDiagnostics.deadline ?? .infinity,
                    ProcessInfo.processInfo.systemUptime + Double(settleResultRowsMs) / 1000)
                resultRows = NativeResultRowSettling(deadline: deadline) { stamp, timeoutMs in
                    try await access.directory.waitResultRows(stamp, timeoutMs: timeoutMs)
                }
            } else {
                resultRows = nil
            }
            var publication = try await NativeNodeQueryPipeline.collectNodes(
                p["target"], op: op, access: access, shareAttributeCatalogues: shareAttributeCatalogues
            ) { node, observedInputWindows in
                let startedAt = ProcessInfo.processInfo.systemUptime
                let fullWindowRead = !op.writable && focusedElement
                @MainActor func sample(
                    _ windows: [AXUIElement: ApplicationElements.InputWindowWitness], refreshing: Bool
                ) async throws -> NativeCollectedObservation {
                    try await access.objects.nativeFacts(
                        node, session: access.session, fields: fields, maxNodes: nodes, maxDepth: depth,
                        childrenPage: childrenPage, relationPage: relationPage, advertisedFields: advertisedFields,
                        followRelations: followRelations, textContent: textContent, actionDetail: actionDetail,
                        focusedElement: focusedElement, fullWindowRead: fullWindowRead && !refreshing,
                        preserveWindowReadRefresh: preserveWindowReadRefresh, resultRows: refreshing ? nil : resultRows,
                        observedInputWindows: windows, viewport: op.writable ? nil : viewport)
                }
                let first = try await sample(observedInputWindows, refreshing: false)
                guard fullWindowRead, childrenPage == nil, relationPage == nil, !preserveWindowReadRefresh,
                    let owner = access.directory.surface(first.surface)?.owner
                else { return first }
                let deadline = min(op.deadline, RequestDiagnostics.deadline ?? .infinity,
                                   RequestDiagnostics.observationBudget?.collectionDeadline ?? .infinity)
                return try await access.accessibilityActivation.settlePendingWebRead(
                    first, pid: owner.processIdentifier, startedAt: startedAt, deadline: deadline, check: {
                        try op.check()
                        try RequestDiagnostics.checkObservationBudget()
                    }
                ) {
                    guard !owner.isTerminated, try access.scopes.observationTarget(p["target"]).node == node else {
                        throw DriverError("the original web observation has expired", code: .staleTarget)
                    }
                    return try await sample(access.directory.observedInputWindows(of: first.surface), refreshing: true)
                }
            }
            if !op.writable, focusedElement, childrenPage == nil, relationPage == nil {
                publication.observationBase = observationBase
            }
            return .observation(publication)
        case .inputContext(let within, let actuator, let receiver, let basis, let currentReceiver):
            return try await .fields(NativeInputContextPipeline.collect(
                p: p, op: op, within: within, actuator: actuator, receiver: receiver, basis: basis,
                currentReceiver: currentReceiver, access: access))
        }
    }
}
