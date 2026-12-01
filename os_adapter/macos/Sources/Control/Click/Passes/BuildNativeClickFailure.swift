// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// A failed mechanism may constrain the SDK's next pre-dispatch inspection.
enum NativeClickRecovery {
    case routeUnavailable
    case refreshCandidate
    case refreshWithinScope
}

struct NativeClickRecoveryContext {
    let request: NativeIntent
    let offer: NativeClickContract?
    let originalElement: Bool
    let prepared: Bool
}

protocol NativeClickMechanismFailure: ClassifiedFailure {
    func recovery(in context: NativeClickRecoveryContext) -> NativeClickRecovery
}

/// RESOURCE: preserve effect evidence and issue bounded continuation facts; Python alone selects the next attempt.
@MainActor enum BuildNativeClickFailurePass {
    static func run(
        _ error: Error, command: NativeUnitCommand, operation: NativeOperation,
        offer: NativeClickContract?, receipt: NativeExecutionReceipt, evidence: NativeClickEvidence
    ) {
        receipt.recordFailure(error)
        if operation.presentedPopupPress != nil {
            // This operation owns one already presented menu. If it can no
            // longer be pressed, a fresh menu must be observed and addressed.
            operation.blockClickContinuation()
            receipt.retryReason = nil
            evidence.fail(dispatch: receipt.dispatch, cleanup: receipt.cleanup, retryReason: nil)
            return
        }
        guard !operation.inputStarted, operation.cleanup == "complete", receipt.dispatch == "notDispatched",
            receipt.cleanup == "complete", evidence.permitsReselection
        else {
            receipt.retryReason = nil
            operation.blockClickContinuation()
            evidence.fail(dispatch: receipt.dispatch, cleanup: receipt.cleanup, retryReason: nil)
            return
        }
        var refreshWithinScope = false
        if let press = offer?.coordinateMenuPress,
            (error as? ClassifiedFailure)?.code == .inputUnavailable
        {
            // Only this optional plan is retired, only within this operation.
            // Re-enter the unchanged coordinate branch before any input; the
            // normal Gate still owns the single bounded refresh allowance.
            press.attempt.rejectedBeforeDispatch = true
            receipt.retryReason = "preconditionChanged"
            refreshWithinScope = true
        } else if let failure = error as? NativeClickMechanismFailure {
            let originalElement = (command.target["node"] as? String)?.isEmpty == false
                && command.target["capture"] is NSNull
                && NSDictionary(dictionary: operation.target).isEqual(to: command.target)
            let context = NativeClickRecoveryContext(
                request: operation.request, offer: offer, originalElement: originalElement,
                prepared: !receipt.preparation.isEmpty || !evidence.preparation.isEmpty)
            switch failure.recovery(in: context) {
            case .routeUnavailable:
                receipt.retryReason = "routeUnavailable"
            case .refreshCandidate:
                receipt.retryReason = "preconditionChanged"
            case .refreshWithinScope:
                receipt.retryReason = "preconditionChanged"
                refreshWithinScope = true
            }
        } else if error is NativeSelectionBasis.Changed {
            receipt.retryReason = "preconditionChanged"
        } else if error is NativePreparationUnavailable {
            receipt.retryReason = "preparationUnavailable"
        } else if (error as? ClassifiedFailure)?.code == .inputUnavailable, !(error is NativeReceiverContinuity.Lost) {
            receipt.retryReason =
                offer.map { [.objectAction, .objectSelection].contains($0.delivery) } == true
                ? "routeUnavailable" : "preconditionChanged"
        }
        if receipt.retryReason == "routeUnavailable" || receipt.retryReason == "preparationUnavailable",
            command.kind == "native_action", offer?.routeFamily == "macos.axAction.AXPress",
            let node = command.target["node"] as? String, operation.target["node"] as? String == node
        {
            operation.undispatchedButtonPress = node
        }
        evidence.fail(dispatch: receipt.dispatch, cleanup: receipt.cleanup, retryReason: receipt.retryReason,
                      refreshWithinScope: refreshWithinScope)
    }
}
