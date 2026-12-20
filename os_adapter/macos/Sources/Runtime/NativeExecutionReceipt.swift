// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Per-step evidence and wire formatting. The executor owns dispatch barriers,
/// live validation and retry authorization; recording a preparation is not input.
@MainActor final class NativeExecutionReceipt {
    let target: [String: Any]
    var dispatch = "notDispatched"
    var detail: String
    var confirmation: String
    var retryReason: String?
    var context: [String: Any]?
    var satisfiedIntent: String?
    var observationIntent: String?
    var observeWindowLayout = false
    var application: [String: Any]?
    var impact: [String: Any]?
    var appChangeInputBaseline: NativeAppObserver.Stamp?
    private(set) var errorCode: FailureCode?
    private(set) var acceptedCount = 0
    private(set) var preparation = [String]()
    private var returnedOptionalActivityPosts = 0
    private(set) var nonRepeatablePreparation = false
    private(set) var cleanup = "complete"
    private var clipboard: String?
    private(set) var clipboardOwnershipLost = false
    private(set) var pasteEditObserved = false
    private let receiverFocus: NativeReceiverFocusHandoff?
    private let onEffect: () -> Void
    var click: NativeClickEvidence?

    init(
        target: [String: Any], detail: String = "Native action dispatched.",
        confirmation: String = "unavailable", receiverFocus: NativeReceiverFocusHandoff? = nil,
        onEffect: @escaping () -> Void
    ) {
        self.target = target
        self.detail = detail
        self.confirmation = confirmation
        self.receiverFocus = receiverFocus
        self.onEffect = onEffect
    }

    func recordPreparation(_ change: String) {
        // The target's own activity, window or receiver may have changed.
        receiverFocus?.discard()
        preparation.append(change)
        onEffect()
    }

    /// Reordering the other process's window is still an observable effect.
    /// Preserve only the pending request; its consumer must recheck the receiver.
    func recordUserWindowRestoration() {
        preparation.append("return focused user window above the background command document")
        onEffect()
    }

    func recordOptionalActivity(_ event: NativePreparationEffect) {
        click?.record(event)
        if event.kind == .focusNotification, event.phase == .returned { returnedOptionalActivityPosts += 1 }
    }
    var hasOnlyReturnedOptionalActivityPreparation: Bool {
        !nonRepeatablePreparation && preparation.count == returnedOptionalActivityPosts
    }
    func recordNonRepeatablePreparation(_ change: String) {
        nonRepeatablePreparation = true
        recordPreparation(change)
    }
    func recordAccepted() { acceptedCount += 1 }
    func recordCleanupUnknown() { cleanup = "unknown" }

    func recordClipboardRestore(
        _ outcome: PasteboardTransaction.RestoreResult, observed edit: NativeTextPasteObservation.Evidence? = nil,
        mainKeyPosted: Bool, scope: NativeTextPasteObservation.EditorScope? = nil
    ) {
        NativeInputActivity.current?.recordClipboardRestoration(outcome)
        pasteEditObserved = mainKeyPosted && edit != nil
        // A field can consume text before its containing UI presents a sheet.
        // Keep that observation with the final read, outside the clipboard lease.
        if pasteEditObserved && scope == .field { observeWindowLayout = true }
        let observed: String
        switch mainKeyPosted ? edit : nil {
        case .wholeValue: observed = " The original editor showed the expected edit and caret."
        case .editedRange:
            observed = " The pasted text, surrounding characters and caret matched in the original editor."
        case nil: observed = ""
        }
        switch outcome {
        case .notUsed: break
        case .unchanged, .restored:
            let result = outcome == .restored
                ? "Original clipboard contents restored." : "The matching clipboard was left unchanged."
            if edit == .wholeValue && mainKeyPosted {
                clipboard = "The original editor contains the expected edit and caret. " + result
                confirmation = "confirmed"
            } else if edit == .editedRange && mainKeyPosted {
                // A bounded read is enough for handback, but gives no
                // authority to confirm unobserved parts of a large buffer.
                clipboard = result + observed
            } else {
                clipboard = result + (mainKeyPosted ? " Target consumption was not confirmed." : "")
            }
        case .ownershipLost:
            clipboardOwnershipLost = true
            if mainKeyPosted {
                clipboard = "Clipboard ownership changed. The target may have read different content." + observed
            } else {
                clipboard = "A later or unconfirmed clipboard owner was preserved."
            }
        case .failed:
            clipboard = "Clipboard restoration failed." + observed
            // The SDK preserves a native failure detail only with its error
            // code. A separate input failure still owns the primary cause.
            if acceptedCount > 0, errorCode == nil { errorCode = .executionUnknown }
            if cleanup == "complete" { cleanup = "failed" }
        }
        if acceptedCount > 0, !mainKeyPosted, let clipboard {
            self.clipboard = "Only the modifier was posted. The paste command was not sent. " + clipboard
        }
    }

    func recordFailure(_ error: Error) {
        let reported = RequestDiagnostics.lifetime?.cancellation?.reportedFailure(error) ?? error
        // The request/operation timer cancels the Swift task. Preserve that
        // known deadline cause instead of exposing an opaque CancellationError.
        // An earlier caller cancellation has no expired deadline and stays one.
        let expired =
            reported is CancellationError
            && RequestDiagnostics.deadline.map { ProcessInfo.processInfo.systemUptime >= $0 } == true
        let cause: Error = expired ? RequestDeadlineExceeded() : reported
        errorCode = (cause as? ClassifiedFailure)?.code ?? .executionFailed
        detail = String(describing: cause)
        confirmation = "notRequested"
        // A later restoration/cleanup failure cannot undo completed input.
        // An interrupted sequence still retains its accepted prefix.
        if acceptedCount > 0, dispatch != "dispatched" {
            dispatch = "partial"
            switch NativeInputActivity.current?.shortcutMain {
            case .notPosted: detail += "\nModifier input was posted. The main key was not posted."
            case .possible: detail += "\nModifier input was posted. The main key may have been posted."
            case .posted: detail += "\nThe main key was posted."
            case nil: break
            }
        }
    }

    var succeeded: Bool { errorCode == nil && cleanup == "complete" }
    var wire: [String: Any] {
        var value: [String: Any] = [
            "target": target, "dispatch": dispatch, "detail": clipboard.map { "\(detail) \($0)" } ?? detail,
            "preparation": preparation, "confirmation": confirmation, "cleanup": cleanup,
            "errorCode": errorCode?.rawValue as Any? ?? NSNull(),
            "retryReason": (cleanup == "complete" ? retryReason : nil) as Any? ?? NSNull(),
            "context": context as Any? ?? NSNull()
        ]
        if let application { value["application"] = application }
        if let impact { value["impact"] = impact }
        if let observationIntent { value["observationIntent"] = observationIntent }
        if let satisfiedIntent { value["satisfiedIntent"] = satisfiedIntent }
        if observeWindowLayout { value["observeWindowLayout"] = true }
        if let appChangeInputBaseline { value["appChangeInputBaseline"] = appChangeInputBaseline.wire }
        if let click { value["click"] = click.wire }
        return value
    }
}
