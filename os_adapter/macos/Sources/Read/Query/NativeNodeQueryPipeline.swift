// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

@MainActor enum NativeNodeQueryPipeline {
    static func collect(
        _ raw: Any?, op: NativeOperation, access: NativeQueryAccess, shareAttributeCatalogues: Bool = false,
        collect: (String) throws -> NativeCollectedObservation
    ) throws -> NativeObservationEncoding.Publication {
        let collection = try NativeQueryPipeline.collect(
            resolveQueryScope: { try access.scopes.observationTarget(raw) },
            collectRequestedFacts: { try collect($0.node) },
            checkQueryBoundary: { _ in try checkBoundary(raw, op: op, access: access) },
            registerObservedObjects: { binding, result in
                try register(result, wire: binding.wire, op: op, access: access)
            })
        return publish(collection, shareAttributeCatalogues: shareAttributeCatalogues)
    }

    static func collectNodes(
        _ raw: Any?, op: NativeOperation, access: NativeQueryAccess, shareAttributeCatalogues: Bool,
        collect: @MainActor (String, [AXUIElement: ApplicationElements.InputWindowWitness]) async throws -> NativeCollectedObservation
    ) async throws -> NativeObservationEncoding.Publication {
        let binding = try ResolveQueryScopePass.run { try access.scopes.observationTarget(raw) }
        let inputWindows = (binding.wire["surface"] as? String).map {
            access.directory.observedInputWindows(of: $0)
        } ?? [:]
        let collection = try await collect(binding.node, inputWindows)
        try CheckQueryBoundaryPass.run(binding) { _ in try checkBoundary(raw, op: op, access: access) }
        try RegisterObservedObjectsPass.run(binding, facts: collection) { binding, result in
            try register(result, wire: binding.wire, op: op, access: access)
        }
        return publish(collection, shareAttributeCatalogues: shareAttributeCatalogues)
    }

    private static func checkBoundary(_ raw: Any?, op: NativeOperation, access: NativeQueryAccess) throws {
        _ = try access.scopes.observationTarget(raw)
        try op.check()
    }

    private static func register(
        _ collection: NativeCollectedObservation, wire: [String: Any], op: NativeOperation, access: NativeQueryAccess
    ) throws {
        if op.writable {
            try access.contracts.selectionBasis(op.token).retain(collection)
        } else {
            access.scopes.observePointer(wire)
        }
    }

    private static func publish(
        _ collection: NativeCollectedObservation, shareAttributeCatalogues: Bool
    ) -> NativeObservationEncoding.Publication {
        let publication = RequestDiagnostics.metrics?.start(.readPublication)
        defer { publication?.end() }
        return NativeObservationEncoding.publish(collection, shareAttributeCatalogues: shareAttributeCatalogues)
    }
}
