// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY: construct only this selected native route; PREPARE/DISPATCH is deferred to its returned closure.
@MainActor enum BuildNativeSelectedTextRoutePass {
    static func run(_ context: NativeRouteContext, editContract: NativeSelectedTextUnit.Contract) throws
        -> SelectedNativeRoute
    {
        let contract = context.resolved.contract
        let op = context.operation
        let bound = context.command.target
        let kind = context.command.kind
        let intentKind = context.operation.request.kind
        let receipt = context.receipt
        let checkBoundary = context.boundary.checkConditions
        let checkSelection = context.boundary.checkSelection
        let markDispatch = context.boundary.markDispatchCheckingReceiver

        let request = try NativeObjectIntent(
            unit: "native_text_edit", kind: intentKind, parameters: op.request.parameters)
        guard ["prepare_receiver", "native_text_edit"].contains(kind), let text = request.value,
            editContract.replace == (intentKind == "replace")
        else { throw DriverError("native selected-text contract mismatch", code: .invalidRequest) }
        let unit: NativeSelectedTextUnit
        if let editor = editContract.webKitRange?.markedField {
            guard kind == "native_text_edit", intentKind == "insert", context.resolved.binding.node == nil,
                contract.actuator == nil, contract.receiver == nil, editContract.chromiumRange == nil,
                op.target["node"] is NSNull, !(bound["capture"] is String)
            else { throw DriverError("marked WebKit editor contract mismatch", code: .invalidRequest) }
            let keyboard = try context.access.units.keyboardUnit(
                context.resolved.binding.unit, actuator: nil, receiver: nil)
            guard keyboard.windowCommandScope, keyboard.element == nil else {
                throw NativeRouteUnavailable(description: "the original keyboard window is unavailable")
            }
            unit = NativeSelectedTextUnit(application: keyboard.application, window: keyboard.window, element: editor)
        } else {
            unit = try context.access.units.selectedTextUnit(
                context.resolved.binding.unit, actuator: contract.actuator, receiver: contract.receiver)
        }
        if let range = editContract.chromiumRange {
            guard kind == "native_text_edit", intentKind == "replace",
                contract.actuator == nil, contract.receiver == nil,
                !(bound["capture"] is String), let node = context.resolved.binding.node,
                node == op.target["node"] as? String
            else { throw DriverError("addressed Chromium range edit contract mismatch", code: .invalidRequest) }
            return .dispatch {
                try validateText(text)
                try checkBoundary()
                do {
                    return try await dispatchChromiumRange(receipt) { accepted in
                        try await NativeChromiumRangeReplacement.deliver(
                            range, element: unit.element, window: unit.window, application: unit.application,
                            text: text, onDispatch: context.boundary.markDispatchCheckingReceiver, onPosted: accepted)
                    }
                } catch let unavailable as NativeRouteUnavailable {
                    if receipt.dispatch == "notDispatched", receipt.cleanup == "complete" {
                        op.recordAddressedRangeEditRefusal()
                    }
                    throw unavailable
                }
            }
        }
        if let range = editContract.webKitRange {
            let node = context.resolved.binding.node
            guard kind == "native_text_edit", intentKind == (range.replace ? "replace" : "insert"), !text.isEmpty,
                contract.actuator == nil, contract.receiver == nil,
                range.markedField != nil || node != nil && node == op.target["node"] as? String
            else { throw DriverError("addressed WebKit range edit contract mismatch", code: .invalidRequest) }
            return .dispatch {
                do {
                    let edited = try unit.deliverWebKitRange(
                        range, text: text, check: checkBoundary,
                        onDispatch: context.boundary.markDispatchCheckingReceiver, onPosted: receipt.recordAccepted)
                    receipt.detail = edited.detail
                    receipt.confirmation = edited.verified ? "confirmed" : "unavailable"
                    return false
                } catch let unavailable as NativeRouteUnavailable {
                    if receipt.dispatch == "notDispatched", receipt.cleanup == "complete" {
                        op.recordAddressedRangeEditRefusal()
                    }
                    throw unavailable
                }
            }
        }
        if kind == "prepare_receiver" {
            return .prepare {
                try await unit.prepare(
                    editContract, text: text, handoff: op.receiverFocus, check: checkBoundary,
                    onPreparation: receipt.recordPreparation, onCleanupUnknown: receipt.recordCleanupUnknown,
                    beforeFocus: { check in
                        try await NativeApplicationContextUnit.beforeEditorFocus(
                            unit, op: op, receipt: receipt, check: check)
                    })
                receipt.detail = "Native editor context confirmed; no text was sent."
                receipt.confirmation = "confirmed"
            }
        }
        return .dispatch {
            let alreadySatisfied = try await unit.deliver(
                editContract, text: text, check: checkBoundary,
                // A selection setter can change the composed
                // control before the separate content setter.
                // Recheck the chosen semantics at both writes,
                // even after the operation has recorded effects.
                onDispatch: { final in
                    if receipt.dispatch != "notDispatched" { try checkSelection() }
                    try markDispatch(final)
                }, onPosted: receipt.recordAccepted)
            receipt.detail =
                alreadySatisfied
                ? (intentKind == "replace"
                    ? "The complete target text is already empty; no replacement input was sent."
                    : "Empty text; no input was sent.")
                : "Native selected-text edit dispatched."
            if alreadySatisfied { receipt.confirmation = "confirmed" }
            return alreadySatisfied
        }

    }

    static func dispatchChromiumRange(
        _ receipt: NativeExecutionReceipt,
        edit: @MainActor (_ accepted: () -> Void) async throws -> NativeElementControl.ActionResult
    ) async throws -> Bool {
        let result = try await edit {
            // The provider has acknowledged the entire, single request even
            // when the page vetoes the edit or observation is cancelled.
            receipt.recordAccepted()
            receipt.dispatch = "dispatched"
        }
        receipt.detail = result.detail
        receipt.confirmation = result.verified ? "confirmed" : "unavailable"
        return false
    }
}
