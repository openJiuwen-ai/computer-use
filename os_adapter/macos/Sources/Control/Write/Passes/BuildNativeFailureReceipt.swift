// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// RESOURCE: preserve failure/effect evidence and authorize only the original non-dispatched retry reasons.
@MainActor enum BuildNativeFailureReceiptPass {
    static func run(
        _ error: Error, kind: String, foreground: Bool, id: String, op: NativeOperation, receipt: NativeExecutionReceipt
    ) {
        receipt.recordFailure(error)
        if receipt.nonRepeatablePreparation {
            // A returned window-local activation notice may have changed
            // context. Retire that background mode before evaluating any
            // newly confirmed route. A title press is outside this allowance.
            guard kind == "prepare_receiver", !foreground,
                (error as? NativePreparationUnavailable)?.windowActivationNotificationOnly == true,
                receipt.errorCode == .inputUnavailable, receipt.dispatch == "notDispatched",
                receipt.cleanup == "complete", op.cleanup == "complete"
            else { return }
        }
        if kind == "clipboard_paste", error is PasteboardTransaction.OwnershipChanged || receipt.clipboardOwnershipLost {
            // Another copy is not permission to reacquire the board. Retire
            // this mechanism, including any newly discovered receiver.
            op.clipboardInterrupted = true
            if receipt.errorCode == .inputUnavailable, receipt.dispatch == "notDispatched", !op.inputStarted,
                receipt.cleanup == "complete", op.cleanup == "complete"
            { receipt.retryReason = "routeUnavailable" }
            return
        }
        let changedIntentEvidence = error as? NativeTextValuePreconditionChanged
        if changedIntentEvidence != nil || error is NativeRouteUnavailable {
            // Both outcomes precede input. Only temporary loss of text
            // evidence allows rechecking the same mechanism.
            if receipt.dispatch == "notDispatched", receipt.cleanup == "complete",
                !op.inputStarted, op.cleanup == "complete"
            {
                if let changedIntentEvidence {
                    if op.retainChromiumTextRecovery(changedIntentEvidence.original, for: receipt.target) {
                        receipt.retryReason = "preconditionChanged"
                    }
                } else { receipt.retryReason = "routeUnavailable" }
            }
            return
        }
        if (error as? ClassifiedFailure)?.code == .permissionRequired,
            receipt.dispatch == "notDispatched", receipt.hasOnlyReturnedOptionalActivityPreparation, receipt.cleanup == "complete",
            !op.inputStarted, op.cleanup == "complete"
        {
            // A late transport qualification can reveal a global requirement.
            // Preserve that reason while allowing the public Gate to consider
            // another route only if its cumulative effect history also permits.
            receipt.retryReason = "routeUnavailable"
        } else if receipt.dispatch == "notDispatched", error is NativeSelectionBasis.Changed {
            receipt.retryReason = "preconditionChanged"
        } else if receipt.dispatch == "notDispatched", (error as? ClassifiedFailure)?.code == .inputUnavailable,
            !(error is NativeReceiverContinuity.Lost)
        {
            // A lost bound App receiver cannot be repaired by
            // re-inspecting and selecting another current control.
            if kind == "prepare_receiver", error is NativePreparationUnavailable {
                if !op.inputStarted, op.cleanup == "complete", receipt.cleanup == "complete",
                    (try? op.check(write: true)) != nil
                { receipt.retryReason = "preparationUnavailable" }
            } else if kind != "prepare_receiver" {
                receipt.retryReason =
                    ["key_sequence", "clipboard_paste", "pointer_sequence"].contains(kind)
                    ? "preconditionChanged" : "routeUnavailable"
            }
        }

    }
}
