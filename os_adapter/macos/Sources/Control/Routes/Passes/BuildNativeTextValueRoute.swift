// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY: construct only this selected native route; PREPARE/DISPATCH is deferred to its returned closure.
@MainActor enum BuildNativeTextValueRoutePass {
    static func checkPreparedEditor(
        _ contract: NativeElementControl.TextValueContract, node: String,
        prepared: (node: String, editor: AXUIElement)?, current: (pid_t) -> AXUIElement?
    ) throws {
        // An accepted focus request can run a page handler which immediately
        // transfers focus. An AXValue fallback would bypass that handler.
        guard let prepared, prepared.node == node, case .providerAtomicFullReplacement(let proof) = contract.semantics,
            let focused = current(proof.presenterPID), !CFEqual(focused, prepared.editor) else { return }
        throw NativeRouteUnavailable(description: "a different editor received focus after replacement preparation")
    }

    static func providerWindow(
        _ contract: NativeElementControl.TextValueContract, foreground: Bool,
        retained: () -> NativeChromiumWindowRead.Input?
    ) -> NativeChromiumWindowRead.Input? {
        guard !foreground, case .providerAtomicFullReplacement(let proof) = contract.semantics,
            let original = retained(), original.process.pid == proof.presenterPID,
            original.window == proof.windowID else { return nil }
        return original
    }

    static func run(_ context: NativeRouteContext, valueContract: NativeElementControl.TextValueContract) throws
        -> SelectedNativeRoute
    {
        let binding = context.resolved.binding
        let op = context.operation
        let kind = context.command.kind
        let intentKind = context.operation.request.kind
        let receipt = context.receipt
        return .dispatch {
            let request = try NativeObjectIntent(unit: kind, kind: intentKind, parameters: op.request.parameters)
            guard kind == valueContract.unit, let text = request.value, let node = binding.node else {
                throw DriverError("native text contract mismatch", code: .invalidRequest)
            }
            try context.boundary.checkConditions()
            let reads = context.access.windowReads
            let scope = binding.wire["surface"] as? String
            let original = reads == nil ? nil : providerWindow(valueContract, foreground: context.command.foreground) {
                scope.flatMap { context.access.scopes.retainedWindowReadInput($0) }
            }
            let edited = try context.access.objects.executeNativeTextValue(
                node, contract: valueContract, text: text, onDispatch: { validate in
                    try context.boundary.markDispatchCheckingReceiver {
                        try validate()
                        try checkPreparedEditor(valueContract, node: node, prepared: op.preparedReplacementEditor) { pid in
                            let root = AXUIElementCreateApplication(pid)
                            guard let focus = AXAccess.element(root, kAXFocusedUIElementAttribute),
                                AXAccess.read(focus, kAXFocusedAttribute).value as? Bool == true else { return nil }
                            return focus
                        }
                    }
                }, originalWindow: { try context.access.scopes.fixedInputWindow(.live(context.command.target))?.window }
            )
            // The covered renderer may publish its changed text after dispatch.
            // Keep this optional tree observation separate from the write receipt.
            if let original, let scope { reads?.record(original, scope: scope) }
            receipt.detail = edited.detail
            receipt.confirmation = edited.verified ? "confirmed" : "unavailable"
            return false
        }

    }
}
