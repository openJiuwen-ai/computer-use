// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics

/// A single operation's global event endpoint and evidence of actual delivery.
@MainActor struct NativeGlobalGesture {
    let operation: NativeOperation
    let receipt: NativeExecutionReceipt
    let endpoint: NativeDesktopEventEndpoint

    func check() throws {
        try operation.check(write: true)
        try Input.requireDesktopInput()
    }

    func willDispatch() throws { try check() }

    func recordPosted() { receipt.recordGlobalEventPosted(operation) }

    var canRelease: Bool { endpoint.canRelease }

    func post(_ event: CGEvent, device: NativeInputActivity.Device, beforeSubmit: () throws -> Void = {}) throws {
        try endpoint.post(event, device: device, beforeSubmit: beforeSubmit)
    }

    func completeEmptyText(kind: String, parameters: [String: Any]) throws -> Bool {
        guard ["insert", "paste"].contains(kind), parameters["text"] as? String == "" else { return false }
        try operation.check(write: true)
        try RequestDiagnostics.checkCancellation()
        _ = try object(parameters, keys: ["text"])
        receipt.confirmation = "confirmed"
        receipt.detail = "Empty text completed; no input events were sent."
        return true
    }

    func keyboardDispatch(checkReceiver: @escaping @MainActor () throws -> Void) -> NativeUnitBoundary.Dispatch {
        { checkEndpoint in
            try checkEndpoint()
            try checkReceiver()
            try check()
        }
    }

    func sendKeyboard(
        _ request: NativeKeyboardIntent, checkReceiver: @escaping @MainActor () throws -> Void = {}
    ) async throws {
        let dispatch = keyboardDispatch(checkReceiver: checkReceiver)
        let delivery = NativeKeyboardDelivery.desktop(endpoint)
        switch request.kind {
        case .key:
            try await Input.preparedKey(
                request.value!, delivery: delivery, validate: check, onDispatch: dispatch,
                onPosted: recordPosted, onCleanupUnknown: receipt.recordCleanupUnknown)
        case .insert:
            try await Input.preparedText(
                request.value!, delivery: delivery, applicationPID: nil, validate: check,
                onDispatch: dispatch, onPosted: recordPosted, onCleanupUnknown: receipt.recordCleanupUnknown)
        case .paste:
            let transaction = try PasteboardTransaction()
            var sent = false
            do {
                try check()
                try transaction.install(request.value!) { receipt.recordPreparation("temporary clipboard payload") }
                try await Input.preparedKey(
                    "super+v", delivery: delivery,
                    validate: { try check(); try transaction.validateOwnership() },
                    onDispatch: dispatch, onPosted: { sent = true; recordPosted() },
                    onCleanupUnknown: receipt.recordCleanupUnknown)
            } catch {
                receipt.recordClipboardRestore(await transaction.finish(sent ? .chordStarted : .unposted))
                throw error
            }
            receipt.recordClipboardRestore(await transaction.finish(sent ? .chordStarted : .unposted))
        case .focus, .replace:
            throw DriverError("this keyboard operation needs an original object", code: .invalidRequest)
        }
    }
}
