// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY: construct only this selected native route; PREPARE/DISPATCH is deferred to its returned closure.
@MainActor enum BuildNativeScrollRoutePass {
    static func run(_ context: NativeRouteContext) throws -> SelectedNativeRoute {
        let contract = context.resolved.contract
        let op = context.operation
        let bound = context.command.target
        let kind = context.command.kind
        let intentKind = context.operation.request.kind
        let foreground = context.command.foreground
        let receipt = context.receipt
        let checkBoundary = context.boundary.checkConditions
        let markDispatch = context.boundary.markDispatchInFlight

        return .dispatch {
            let scroll = try NativeScrollIntent(
                unit: kind, kind: intentKind, parameters: op.request.parameters, foreground: foreground)
            guard let actuator = contract.actuator, let region = actuator.region, let bar = actuator.bar else {
                throw DriverError("native scroll contract mismatch", code: .invalidRequest)
            }
            let unit = try context.access.units.scrollUnit(bound, actuator: actuator)
            let receivers = region == bar ? [region, actuator.node] : [region, bar, actuator.node]
            try await unit.perform(
                scroll, check: checkBoundary,
                checkContinuation: {
                    try op.check(write: true)
                    for ref in receivers {
                        var receiver = bound
                        receiver["node"] = ref
                        let blocked = try context.access.scopes.inputBinding(
                            receiver, input: true, addressedAction: false).blocked
                        guard blocked.isEmpty else {
                            throw DriverError(
                                "target became blocked by modal \(blocked.joined(separator: ", "))",
                                code: .blockedByModal)
                        }
                    }
                    try op.check(write: true)
                    try RequestDiagnostics.checkCancellation()
                }, onDispatch: markDispatch, onAccepted: receipt.recordAccepted)
            receipt.detail =
                "\(receipt.acceptedCount) native page actions dispatched; resulting content position unconfirmed."
            return false
        }

    }
}
