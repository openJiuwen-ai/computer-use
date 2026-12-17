// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY: construct only this selected native route; PREPARE/DISPATCH is deferred to its returned closure.
@MainActor enum BuildNativeReceiverRoutePass {
    static func run(_ context: NativeRouteContext, receiverContract: NativeReceiverPreparation.Contract) throws
        -> SelectedNativeRoute
    {
        let contract = context.resolved.contract
        let op = context.operation
        let kind = context.command.kind
        let intentKind = context.operation.request.kind
        let receipt = context.receipt
        let checkBoundary = context.boundary.checkConditions

        guard kind == "prepare_receiver", ["insert", "replace", "paste"].contains(intentKind) else {
            throw DriverError("native receiver preparation does not authorize input", code: .invalidRequest)
        }
        if intentKind == "paste" {
            _ = try NativeKeyboardIntent(
                unit: "clipboard_paste", kind: intentKind, parameters: op.request.parameters, foreground: false)
        } else {
            _ = try NativeObjectIntent(unit: "native_text_edit", kind: intentKind, parameters: op.request.parameters)
        }
        let selected = try context.access.units.selectedTextUnit(
            context.resolved.binding.unit, actuator: contract.actuator, receiver: contract.receiver)
        let unit = NativeReceiverPreparation(
            application: selected.application, window: selected.window, element: selected.element,
            receiverRelation: selected.receiverRelation, cellEditor: selected.cellEditor)
        return .prepare {
            var prepared: NativePreparedWebEditor?
            try await unit.prepare(
                check: { try unit.validate(receiverContract, check: checkBoundary) },
                ready: { try unit.readiness().ready }, onPreparation: receipt.recordPreparation,
                beforeFocus: { check in
                    // Focusing an inactive remote editor directly can briefly
                    // transfer the real foreground to its presenter. Offer local
                    // process activity first, without granting any input route.
                    guard intentKind != "paste", selected.cellEditor == nil, selected.receiverRelation == nil,
                        !BackgroundTarget(selected.application).isForeground,
                        let identity = NativeSelectedTextProviderQualification.sampleWebContentIdentity(
                            element: selected.element, presenterPID: selected.application.processIdentifier)
                    else { return false }
                    let context = NativeApplicationContextUnit(
                        application: selected.application, commandWindow: BackgroundEvents.nativeWindowID(selected.window))
                    let outcome = try await context.prepare(
                        requirement: .optional, check: check, onPreparation: receipt.recordPreparation,
                        onCleanupUnknown: receipt.recordCleanupUnknown,
                        onNativePreparation: receipt.recordOptionalActivity)
                    guard outcome == .posted || outcome == .activityObserved else { return false }
                    prepared = NativePreparedWebEditor(
                        editor: selected.element, window: selected.window, provider: identity.process)
                    return true
                })
            op.preparedWebEditor = prepared
            receipt.detail = "Native receiver context confirmed; inspect editing capability before sending text."
            receipt.confirmation = "confirmed"
        }

    }
}
