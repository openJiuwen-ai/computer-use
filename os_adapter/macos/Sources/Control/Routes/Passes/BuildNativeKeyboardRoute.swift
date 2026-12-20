// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY: construct only this selected native route; PREPARE/DISPATCH is deferred to its returned closure.
@MainActor enum BuildNativeKeyboardRoutePass {
    static func run(
        _ context: NativeRouteContext, expected: NativeKeyboardIntent.Kind,
        replacement: NativeReplacementUnit.Selection?, textPolicy: NativeKeyboardInterpreterEvidence.Policy
    ) throws -> SelectedNativeRoute {
        let contract = context.resolved.contract
        let op = context.operation
        let bound = context.command.target
        let kind = context.command.kind
        let intentKind = context.operation.request.kind
        let foreground = context.command.foreground
        let id = context.command.primitiveID
        let receipt = context.receipt
        let checkBoundary = context.boundary.checkConditions
        let markDispatch = context.boundary.markDispatchCheckingReceiver

        let keyboard = try NativeKeyboardIntent(
            unit: kind, kind: intentKind, parameters: op.request.parameters, foreground: foreground)
        guard keyboard.kind == expected else {
            throw DriverError("keyboard primitive intent changed", code: .invalidRequest)
        }
        if expected == .paste, op.clipboardInterrupted {
            throw NativeRouteUnavailable(description: "a newer clipboard owner interrupted this paste")
        }
        var unit = try context.access.units.keyboardUnit(
            context.resolved.binding.unit, actuator: contract.actuator, receiver: contract.receiver)
        if keyboard.kind == .key, unit.windowCommandScope, keyboard.usesWindowCommand() {
            unit.coldCommand = op.coldWindowCommand
        }
        unit.originalAddressedElement = contract.node != nil
            && contract.node == op.target["node"] as? String && contract.actuator == nil
            && contract.receiver == nil && !(bound["capture"] is String)
        unit.preparedWebEditor = op.preparedWebEditor
        if let entry = contract.keyboardInsertion ?? replacement?.keyboardEntry {
            guard let element = unit.element, contract.actuator == nil, contract.receiver == nil,
                let node = contract.node, node == bound["node"] as? String,
                node == op.target["node"] as? String, !(bound["capture"] is String),
                NativeKeyboardTextEntry.read(element) == entry
            else { throw NativeRouteUnavailable(description: "original keyboard text-entry contract changed") }
            unit.keyboardInsertion = contract.keyboardInsertion
            unit.insertionSelection = op.keyboardInsertionSelection
        }
        if let provider = contract.geckoKeyboardInsertion {
            guard expected == .insert, provider == op.geckoTextProvider,
                unit.originalAddressedElement, unit.keyboardInsertion?.isPlainTextControl == true,
                let element = unit.element, CFEqual(element, provider.element), CFEqual(unit.window, provider.window),
                provider.pid == unit.application.processIdentifier
            else { throw NativeRouteUnavailable(description: "original process text insertion contract changed") }
            unit.geckoInsertion = provider
        }
        if let element = unit.element, AXAccess.read(element, kAXEnabledAttribute).value as? Bool == false {
            throw DriverError("the selected keyboard target is disabled", code: .inputUnavailable)
        }
        if expected == .replace, replacement?.keyboardEntry == nil {
            try checkReplacementContract(replacement) {
                unit.element.flatMap { NativeReplacementUnit(element: $0).contract() }
            }
        }
        let unconstrained = bound["node"] is NSNull && contract.within.isEmpty && contract.actuator == nil
            && contract.receiver == nil && unit.receiverRelation == nil
        func scopedBoundary(_ anchor: NativeKeyboardBoundaryAnchor?, phase: String) -> (
            check: @MainActor () throws -> Void, report: () -> Void
        ) {
            var policy = NativeKeyboardBoundaryPolicy(eligible: anchor != nil)
            let check: @MainActor () throws -> Void
            if let anchor {
                check = context.boundary.keyboardDispatchCheck {
                    try sampleKeyboardBoundary(
                        &policy, projection: { try context.access.scopes.keyboardBoundary(anchor) },
                        legacy: { try context.access.scopes.legacyKeyboardBoundary(anchor) })
                }
            } else {
                check = {
                    policy.recordLegacySample()
                    try checkBoundary()
                }
            }
            return (check, {
                diagnose(
                    ["kind": "keyboard_boundary_summary", "phase": phase, "eligible": anchor != nil,
                     "projectionHits": policy.projectionHits, "legacySamples": policy.legacySamples,
                     "firstNeedLegacy": policy.firstNeedLegacy as Any? ?? NSNull()] as [String: Any])
            })
        }
        if kind == "prepare_receiver" {
            return .prepare {
                unit.coldCommand?.discard()
                let anchor: NativeKeyboardBoundaryAnchor?
                if unconstrained, try unit.ordinaryKeyBoundaryEvidence(keyboard, textPolicy: textPolicy) {
                    anchor = try context.access.scopes.keyboardBoundaryAnchor(
                        bound, application: unit.application, window: unit.window)
                } else { anchor = nil }
                let boundary = scopedBoundary(anchor, phase: "preparation")
                defer { boundary.report() }
                try await unit.prepare(
                    keyboard, replacement: replacement, textPolicy: textPolicy, handoff: op.receiverFocus,
                    check: boundary.check, onPreparation: receipt.recordPreparation,
                    onCleanupUnknown: receipt.recordCleanupUnknown,
                    onNonRepeatablePreparation: receipt.recordNonRepeatablePreparation,
                    onReplacementFocus: { element in
                        if let node = contract.node { op.preparedReplacementEditor = (node, element) }
                    })
                if !foreground, keyboard.kind == .paste, let proof = contract.pasteFocus,
                    try await NativeChromiumPasteFocus.prepare(proof, unit: unit, check: boundary.check,
                        onPreparation: receipt.recordNonRepeatablePreparation, onCleanupUnknown: receipt.recordCleanupUnknown) {
                    op.preparedPasteEditor = proof.editor
                }
                confirmPreparation(keyboard.kind, receipt: receipt)
            }
        }
        return .dispatch {
            let originalState = try await NativeKeyboardUnit.documentNavigationState(
                key: keyboard.key, windowScope: unconstrained && unit.windowCommandScope && !foreground
                    && !(bound["capture"] is String) && !op.preparationConfirmed(id),
                sample: { try unit.sample() }) { window in
                    let target = BackgroundTarget(unit.application)
                    guard BackgroundEvents.nativeWindowID(unit.window) == window,
                          !target.isForeground, SyntheticFocusCoordinator.shared.currentActivationPost(target) == nil
                    else { return false }
                    try checkBoundary()
                    let result = try await NativeApplicationContextUnit.prepareObjectWrite(
                        NativeApplicationContextUnit(application: unit.application, commandWindow: window),
                        op: op, receipt: receipt, requirement: .optional)
                    return result == .posted || result == .activityObserved
                }
            let windowHandoff = try NativeKeyboardWindowHandoff.candidate(
                unit, kind: keyboard.kind, windowScoped: unconstrained && bound["rootWindow"] is String
                    && bound["capture"] is NSNull, state: originalState)
                ?? (foreground ? nil : NativeKeyboardWindowHandoff.nativeEditor(
                    unit, kind: keyboard.kind, state: originalState))
            let handoffScope = windowHandoff != nil ? NativeForegroundRestorationScope.current : nil
            let preparedState: NativeKeyboardUnit.State?
            if let windowHandoff, let handoffScope {
                let budget = op.keyboardPause ?? NativeKeyboardWindowHandoff.PauseBudget()
                op.keyboardPause = budget
                preparedState = try await NativeInputActivity.$stage.withValue(.preparation) {
                    try await windowHandoff.prepare(
                        unit, in: handoffScope, budget: budget,
                        observeField: context.access.observeField, check: checkBoundary,
                        onPreparation: receipt.recordPreparation)
                }
                handoffScope.willDispatchInput()
            } else { preparedState = nil }
            var routeFacts: NativeKeyboardBoundaryRouteFacts?
            let delivery = try unit.selectedDelivery(
                keyboard, textPolicy: textPolicy, state: preparedState ?? originalState, onSelection: { routeFacts = $0 })
            let anchor: NativeKeyboardBoundaryAnchor?
            if unconstrained, routeFacts?.localProcess == true, routeFacts?.localBoundaryEvidence == true,
                routeFacts?.sameKeyboardSurface == true
            {
                anchor = try context.access.scopes.keyboardBoundaryAnchor(
                    bound, application: unit.application, window: unit.window)
            } else {
                anchor = nil
            }
            let eligible = NativeKeyboardBoundaryPolicy.eligible(
                windowCommand: unit.windowCommandScope, unconstrained: unconstrained, sameRoot: anchor != nil,
                exactNativeID: anchor != nil, localProcess: routeFacts?.localProcess == true,
                localBoundaryEvidence: routeFacts?.localBoundaryEvidence == true,
                sameKeyboardSurface: routeFacts?.sameKeyboardSurface == true)
            var dispatchUnit = unit
            let dispatchFocus = NativeKeyboardRecipient.DispatchFocus()
            let direct = unit.receiverRelation == nil && unit.cellEditor == nil
            let addressed = direct && unit.originalAddressedElement
            let clearing = addressed && keyboard.kind == .replace && keyboard.value?.isEmpty == true
            let windowPaste = keyboard.kind == .paste && direct && unit.windowCommandScope && unit.element == nil
            let visibilityWindow = delivery.processRecipient?.visibilityWindow(
                for: keyboard.kind, foreground: foreground, owner: unit.application.processIdentifier,
                key: addressed ? keyboard.key : nil, clearing: clearing)
            if keyboard.kind == .paste {
                dispatchUnit.preparedPasteEditor = op.preparedPasteEditor
                if let mapping = visibilityWindow,
                    let focus = op.preparedPasteEditor ?? AXAccess.element(
                        AXUIElementCreateApplication(mapping.pid), kAXFocusedUIElementAttribute),
                    BackgroundEvents.hostedWebArea(focus, in: mapping, actual: mapping.pid) != nil
                {
                    let owner = unit.application
                    let sharing = context.access.sharing
                    dispatchUnit.preparePasteVisibility = { onUnconfirmedStop in
                        try await sharing.prepareWindowVisibility(
                            mapping, owner: owner, purpose: .paste, onUnconfirmedStop: onUnconfirmedStop)
                    }
                }
            }
            let boundary = scopedBoundary(eligible ? anchor : nil, phase: "dispatch")
            defer { boundary.report() }
            if eligible, let anchor {
                guard routeFacts?.nativeID == anchor.nativeID else {
                    throw DriverError("original keyboard native window changed during selection", code: .staleTarget)
                }
                dispatchUnit.dispatchExpectedNativeID = anchor.nativeID
            }
            let checkSavePanelPath: (@MainActor (NativeSavePanelPathContinuation.Proof) throws -> Void)?
            if keyboard.kind == .insert, bound["node"] is String, contract.within.isEmpty,
                contract.actuator == nil, contract.receiver == nil
            {
                checkSavePanelPath = { proof in
                    try context.boundary.keyboardDispatchCheck {
                        try context.access.scopes.savePanelPathBoundary(bound, proof: proof)
                    }()
                }
            } else { checkSavePanelPath = nil }
            let order = keyboard.kind == .insert && !foreground
                ? NativeMenuWindowOrder.captureText(app: unit.application, window: unit.window, delivery: delivery) : nil
            var restoredAtCount = 0
            let allowsHandoff = keyboard.kind == .insert && unconstrained && unit.windowCommandScope
                && !(bound["capture"] is String)
            let input: @MainActor () async throws -> Bool = {
                let check: @MainActor () throws -> Void = {
                    try boundary.check()
                    try handoffScope?.validateLocalWindowSelection(requireSelected: true)
                }
                let plainInsert = keyboard.kind == .insert && addressed && contract.within.isEmpty
                let original =
                    (unconstrained || plainInsert) && windowHandoff == nil && visibilityWindow == nil
                    ? originalState : nil
                try checkReceiverQuery(keyboard, unit: dispatchUnit, delivery: delivery, original: original,
                                       operation: op, handoff: handoffScope, check: check)
                return try await dispatchUnit.deliver(
                    keyboard, delivery: delivery, dispatchFocus: dispatchFocus, replacement: replacement,
                    prepared: preparedState != nil || op.preparationConfirmed(id), check: check,
                    onDispatch: markDispatch, onPosted: receipt.recordAccepted, onPreparation: receipt.recordPreparation,
                    onClipboardRestore: { result, observed, posted in
                        receipt.recordClipboardRestore(
                            result, observed: observed?.change.evidence, mainKeyPosted: posted, scope: observed?.scope)
                        handoffScope?.observeLocalPaste(receipt, restoration: result, mainKeyPosted: posted)
                    }, onCleanupUnknown: receipt.recordCleanupUnknown,
                    earlierMenu: op.conflictingKeyMenu, allowsAttachedEditorHandoff: allowsHandoff,
                    onMenuDuringInsertion: { menu in
                        if let order, receipt.acceptedCount > restoredAtCount,
                            await order.afterCompletedInput(receipt, operation: op, observed: menu) {
                            restoredAtCount = receipt.acceptedCount
                        }
                    }, checkSavePanelPath: checkSavePanelPath, pasteObserverBaseline: { op.appChangeInputBaseline },
                    waitForPasteEdit: { timeoutMs in
                        guard let stamp = op.appChangeInputBaseline, let wait = context.access.waitAfterLatestChange
                        else { return false }
                        let events = await wait(unit.application, stamp, timeoutMs)
                        return events.contains("AXValueChanged") || events.contains("AXSelectedTextChanged")
                    })
            }
            let outcome: Result<Bool, Error>
            do {
                // Deep local web editors can be outside the short paste preflight.
                // Observe them only after handback, never by extending that lease.
                let observePaste = dispatchUnit.preparePasteVisibility == nil && (addressed || windowPaste)
                if keyboard.kind != .paste || observePaste,
                    let mapping = visibilityWindow, let recipient = delivery.processRecipient
                {
                    let command = keyboard.kind == .key || keyboard.kind == .paste || clearing
                    var refresh: NativeRendererValueRefresh?
                    outcome = .success(try await withEditorVisibility(receipt, prepare: { onStart, pending in
                        try await context.access.sharing.prepareWindowVisibility(
                            mapping, owner: unit.application, purpose: .editor(op.token),
                            requiresVisibility: { deadline in
                                guard let focus = command ? dispatchFocus.expected : recipient.expectedLocalFocus,
                                    try recipient.ownsRendererEditor(
                                        until: deadline, command: command ? focus : nil, windowPaste: windowPaste)
                                else { return false }
                                if keyboard.kind == .replace, let text = keyboard.value {
                                    refresh = .init(editor: focus.element, expected: text, deadline: deadline)
                                }
                                return true
                            },
                            onStart: onStart, onUnconfirmedStop: pending)
                    }, observe: { try await refresh?.observe(in: $0) }, input: input))
                } else { outcome = .success(try await input()) }
            } catch { outcome = .failure(error) }
            // A later scalar can fail after the receiver has already opened a
            // menu. Return the user's window order before propagating the result.
            if receipt.acceptedCount > restoredAtCount { await order?.afterCompletedInput(receipt, operation: op) }
            let alreadySatisfied = try outcome.get()
            receipt.detail =
                alreadySatisfied
                ? "The complete target text is already empty; no replacement input was sent."
                : dispatchedDetail(keyboard.kind, unit: dispatchUnit, focus: dispatchFocus)
            if alreadySatisfied { receipt.confirmation = "confirmed" }
            return alreadySatisfied
        }

    }

    static func checkReceiverQuery(
        _ request: NativeKeyboardIntent, unit: NativeKeyboardUnit, delivery: NativeKeyboardDelivery,
        original: NativeReceiverSnapshot?, operation: NativeOperation,
        handoff: NativeForegroundRestorationScope? = nil, check: () throws -> Void
    ) throws {
        // An owned document switch already checked the target. Keep
        // the live owner check while discovering the local receiver.
        // Clipboard preparation and every down still run the full check.
        if let handoff, handoff.borrowingLocalWindow, request.kind == .key || request.kind == .paste,
            let recipient = delivery.processRecipient, recipient.pid == unit.application.processIdentifier,
            recipient.presenter == recipient.pid, recipient.remoteElement == nil, recipient.remoteRoute == nil
        {
            try handoff.validateLocalWindowSelection(requireSelected: true)
            return
        }
        // Discovery is read-only for local keys and literal insertion.
        // Full checks still precede handback and each down, including the
        // first modifier or scalar. Clipboard and replacement have extra
        // effects and keep their own earlier boundary.
        let windowReceiver = unit.windowCommandScope && unit.element == nil
        let insertReceiver = request.kind == .insert && (windowReceiver || unit.originalAddressedElement)
        guard request.kind == .key && windowReceiver || insertReceiver, unit.receiverRelation == nil,
            unit.cellEditor == nil,
            let original, original.windowRoute == "yes", original.scopeRoute == "yes",
            original.window.map({ CFEqual($0, unit.window) }) == true,
            let recipient = delivery.processRecipient, let window = recipient.localKeyboardWindow,
            window.pid == unit.application.processIdentifier, window.id == recipient.window,
            recipient.pid == window.pid, recipient.presenter == window.pid,
            recipient.remoteRoute == nil, recipient.remoteElement == nil else { return try check() }
        try operation.check(write: true)
        try RequestDiagnostics.checkCancellation()
    }

    static func withEditorVisibility(
        _ receipt: NativeExecutionReceipt,
        prepare: @MainActor (_ onStart: @escaping @MainActor () -> Void, _ pending: (PasteVisibilityLease) -> Void)
            async throws -> PasteVisibilityLease?,
        observe: @MainActor (PasteVisibilityLease) async throws -> Void = { _ in },
        input: @MainActor () async throws -> Bool
    ) async throws -> Bool {
        // Making a covered renderer visible during layout typing can open a
        // completion list and take AX focus from the original editor. Refresh
        // only after every input pair is complete. Never use it for retry.
        let satisfied = try await input()
        guard !satisfied, receipt.acceptedCount > 0 else { return satisfied }
        // Observation may be cancelled after the last pair was released.
        // Preserve the complete dispatch without claiming the editor changed.
        receipt.dispatch = "dispatched"
        // A failed handback or unconfirmed release already needs cleanup.
        // Do not start another resource whose stop could mask that failure.
        guard receipt.cleanup == "complete" else { return satisfied }
        var lease: PasteVisibilityLease?
        var failure: Error?
        do {
            if let active = try await prepare({
                receipt.recordPreparation("request temporary sharing of the original window to observe the edit")
            }, { lease = $0 }) {
                lease = active
                try await observe(active)
            }
        } catch { failure = error }
        if let lease, !(await lease.stop()) { receipt.recordCleanupUnknown() }
        if let failure { throw failure }
        return satisfied
    }

    static func confirmPreparation(_ kind: NativeKeyboardIntent.Kind, receipt: NativeExecutionReceipt) {
        receipt.detail = kind == .focus
            ? "Keyboard focus confirmed for the requested target."
            : "Keyboard receiver confirmed; no requested input was sent."
        receipt.confirmation = "confirmed"
    }

    static func dispatchedDetail(
        _ kind: NativeKeyboardIntent.Kind, unit: NativeKeyboardUnit, focus: NativeKeyboardRecipient.DispatchFocus
    ) -> String {
        // Use the responder bound by the last key-down check. The key may
        // already have changed focus by the time we compose this receipt.
        if kind == .key, unit.windowCommandScope, unit.element == nil,
            unit.receiverRelation == nil, focus.expected == nil
        {
            return "Key sent to the window. In-app receiver unconfirmed."
        }
        return "\(kind.rawValue) dispatched to the selected receiver."
    }

    static func checkReplacementContract(
        _ selected: NativeReplacementUnit.Selection?, sample: () -> NativeReplacementUnit.Selection?
    ) throws {
        guard let selected, sample() == selected.axContract else {
            throw DriverError("the selected replacement contract changed", code: .inputUnavailable)
        }
    }

    /// Parent composition for this selected route. Ports remain explicit at
    /// the callsite; the policy helper has no AX/full-scope API or input effects.
    static func sampleKeyboardBoundary(
        _ policy: inout NativeKeyboardBoundaryPolicy, projection: () throws -> NativeKeyboardBoundaryPolicy.Decision,
        legacy: () throws -> [String]
    ) throws -> [String] {
        if policy.mode == .projection {
            let decision = try projection()
            policy.recordProjection(decision)
            switch decision {
            case .confirmed: return []
            case .needsLegacy: break  // absorbing transition already recorded
            }
        }
        policy.recordLegacySample()
        return try legacy()
    }

}
