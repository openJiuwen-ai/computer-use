// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Explicit object-action composition: required original-document preparation,
/// then one addressed action inside its final boundary.
@MainActor enum NativeObjectActionPipeline {
    static func dispatchMenuOpen(
        receipt: NativeExecutionReceipt, observe: @MainActor () -> NativePresentedMenu.Proof?,
        action: @MainActor () throws -> Void
    ) throws {
        do {
            try action()
        } catch {
            try confirmMenuOpen(error, receipt: receipt, observe: observe)
        }
    }

    private static func confirmMenuOpen(
        _ error: Error, receipt: NativeExecutionReceipt, observe: @MainActor () -> NativePresentedMenu.Proof?
    ) throws {
        guard receipt.dispatch == "unknown", let failure = error as? DriverError,
            failure.effect == .possible, let status = failure.nativeMenuOpenStatus, status == .cannotComplete,
            let popup = observe()
        else { throw error }
        receipt.dispatch = "dispatched"
        receipt.confirmation = "confirmed"
        receipt.detail = "Observed the original context menu after the native action returned AX error \(status.rawValue)."
        diagnose(["kind": "native_menu_open_confirmed", "status": status.rawValue, "popup": popup.popup,
                  "pid": popup.process.pid])
    }

    /// Physical window raising has no background dispatch. Confirm an already
    /// satisfied request before either object or menu preparation can change it.
    static func windowRaise(_ context: NativeRouteContext, name: String, description: String?) throws -> SelectedNativeRoute? {
        let op = context.operation
        guard op.intent == "action", name == kAXRaiseAction else { return nil }
        let plan = try ResolveNativeObjectActionPass.run(unit: context.command.kind, intent: op.request,
            node: context.resolved.binding.node, action: name, description: description)
        let facts = try context.access.objects.nativeExplicitActionFacts(plan.node, request: plan.request.value!)
        guard facts.actions?.count == 1, facts.actions?.first?.name == name else {
            throw DriverError("the declared raise action changed", code: .staleTarget)
        }
        guard let observe = facts.windowRaiseObservation else { return nil }
        return .confirm {
            try context.boundary.checkConditions()
            try context.boundary.checkSelection()
            guard context.command.kind == "native_action" else {
                throw DriverError("window-order observation requires an explicit native action", code: .invalidRequest)
            }
            let refusal = observe().refusal
            try op.check(write: true)
            try RequestDiagnostics.checkCancellation()
            if let refusal {
                // This observation answers the only resolved explicit action.
                // Reselecting the same AXRaise would discard its specific result.
                context.receipt.recordFailure(DriverError(refusal, code: .inputUnavailable))
                return
            }
            guard op.intentEvidence else {
                throw DriverError("the client cannot receive a window-order confirmation", code: .unsupportedOperation)
            }
            context.receipt.confirmation = "confirmed"
            context.receipt.satisfiedIntent = "windowAlreadyFront"
            context.receipt.detail = "The original window is already frontmost."
        }
    }

    static func select(_ context: NativeRouteContext, name: String, description: String?) throws -> SelectedNativeRoute
    {
        let binding = context.resolved.binding
        let contract = context.resolved.contract
        let op = context.operation
        let kind = context.command.kind
        let plan = try ResolveNativeObjectActionPass.run(
            unit: kind, intent: op.request, node: binding.node, action: name, description: description)
        let request = plan.request, node = plan.node

        @MainActor func facts() throws -> NativeElementControl.ActionFacts {
            let current: NativeElementControl.ActionFacts
            if request.kind == "action" {
                current = try context.access.objects.nativeExplicitActionFacts(node, request: request.value!)
            } else {
                current = try context.access.objects.nativeActionFacts(node)
            }
            return try current.resolvingDocument {
                try context.access.scopes.fixedInputWindow(.live(context.command.target))
            }
        }
        let documentScope = NativeActionDocumentContexts.Scope(
            node: node, surface: try string(binding.wire["surface"], label: "surface"), within: contract.within,
            actuator: contract.actuator, receiver: contract.receiver)
        @MainActor func originalDocument() throws -> NativeActionDocumentContract? {
            guard name == kAXPressAction else { return nil }
            if let retained = contract.actionDocument { return retained }
            return try op.actionDocuments.context(documentScope) { try facts().document }
        }
        @MainActor func checkActionDeclaration() throws -> NativeElementControl.ActionFacts {
            try context.boundary.checkConditions()
            let current = try facts()
            try context.boundary.checkConditions()
            let matches =
                request.kind == "action"
                ? current.actions?.count == 1 && current.actions?.first?.name == name
                : NativeAction.matches(current.actions, name: name, description: description)
            guard matches, !op.actionIntentOffers || request.kind != "openMenu" || current.openMenuAction == name else { throw DriverError("the selected native action changed", code: .staleTarget) }
            return current
        }
        let checkPreparationAction: @MainActor () throws -> Void = { _ = try checkActionDeclaration() }
        @discardableResult @MainActor func checkReadyAction() throws -> NativeElementControl.ActionFacts {
            let current = try checkActionDeclaration()
            guard current.permitsAction(name) else {
                throw DriverError("the selected action became disabled", code: .inputUnavailable)
            }
            return current
        }
        @MainActor func prepareLocalContext(_ check: @escaping @MainActor () throws -> Void) async throws {
            if let local = try context.access.units.actionContextUnit(context.command.target, action: name) {
                try check()
                _ = try await local.prepare(
                    requirement: .optional,
                    check: check, onPreparation: context.receipt.recordPreparation,
                    onCleanupUnknown: context.receipt.recordCleanupUnknown, onNativePreparation: { _ in })
                try check()
            }
        }
        if kind == "prepare_receiver" {
            return .prepare {
                try checkPreparationAction()
                guard let retained = try originalDocument(), retained.selectionRequired else {
                    throw DriverError(
                        "this object action has no known original document context to prepare", code: .inputUnavailable)
                }
                if try retained.observe() != .target {
                    // Window selection is admitted independently from whether
                    // its controls are currently enabled. Every preparation
                    // still checks the original object, action and scope.
                    try await prepareLocalContext(checkPreparationAction)
                    try await NativeDocumentActionPreparationPipeline.run(
                        retained.unit, check: checkPreparationAction, onPreparation: context.receipt.recordPreparation,
                        onNativePreparation: { _ in },
                        onWait: { _ in })
                } else {
                    try checkReadyAction()
                }
                context.receipt.detail = "Original document action context prepared; no requested action was sent."
                context.receipt.confirmation = "confirmed"
            }
        }
        return .dispatch {
            try await context.access.settlePendingWebPress(
                context.command.target, action: name, check: context.boundary.checkConditions)
            let current = try checkReadyAction()
            if let opener = current.qtPopupOpener, opener.applies(action: name),
                let local = try context.access.units.actionContextUnit(context.command.target, action: name)
            {
                let checkPopupOpener: @MainActor () throws -> Void = {
                    guard try checkReadyAction().qtPopupOpener == opener else {
                        throw DriverError("the original Qt popup opener changed during preparation", code: .staleTarget)
                    }
                }
                let outcome = try await local.prepare(
                    requirement: .activeWhenKnownInactive, check: checkPopupOpener,
                    onPreparation: context.receipt.recordPreparation,
                    onCleanupUnknown: context.receipt.recordCleanupUnknown, onNativePreparation: { _ in })
                try NativeQtPopupOpener.requirePrepared(outcome)
                try checkPopupOpener()
            }
            if let retained = try originalDocument(), try retained.observe() == .other,
                !op.preparationConfirmed(context.command.primitiveID)
            {
                // The selected document may have changed since route selection.
                // Re-observe the same contract before selecting preparation;
                // no requested action has entered its dispatch barrier.
                throw NativeSelectionBasis.Changed()
            }
            let confirmsMenuOpen = request.kind == "openMenu" && name == kAXShowMenuAction
            var menuObservation: NativeMenuOpenObservation?
            var earlyPopup: NativePresentedMenu.Proof?
            var confirmedMenu: NativePresentedMenu.Proof?
            var earlyRestoreInvoked = false
            let menuOrder: NativeMenuWindowOrder?
            if context.command.foreground {
                menuOrder = nil
            } else if name == kAXShowMenuAction {
                menuOrder = NativeMenuWindowOrder.captureContextMenu(
                    binding: context.command.target, scopes: context.access.scopes)
            } else {
                menuOrder = NativeMenuWindowOrder.capture(
                    action: name, binding: context.command.target, scopes: context.access.scopes)
            }
            let pendingObservation: NativeMenuOpenObservation?
            if confirmsMenuOpen, let menuOrder, menuOrder.supportsPendingMenuOpen,
                let observed = NativeMenuOpenObservation.capture(
                    binding: context.command.target, scopes: context.access.scopes, operation: op),
                observed.matches(menuOrder)
            {
                pendingObservation = observed
            } else {
                pendingObservation = nil
            }
            let checkedAction: NativeUnitBoundary.Dispatch = { configure in
                try context.boundary.checkConditions()
                if name == kAXPressAction {
                    let retained = try originalDocument()
                    try NativeActionDocumentPolicy.checkDispatch(
                        retained?.unit, required: retained?.selectionRequired == true, retained: retained)
                }
                if confirmsMenuOpen {
                    if let pendingObservation {
                        menuObservation = pendingObservation.isFreshAtDispatch() ? pendingObservation : nil
                    } else {
                        menuObservation = NativeMenuOpenObservation.capture(
                            binding: context.command.target, scopes: context.access.scopes, operation: op)
                    }
                }
                try context.boundary.checkConditions()
                try context.boundary.markDispatchCheckingReceiver(configure)
            }
            let requestedActionReturned: @MainActor () -> Void = {
                if op.actionIntentOffers, request.kind == "openMenu" { context.receipt.observationIntent = "openMenu" }
            }
            let actionBoundary: @MainActor () throws -> Void = { try checkedAction {} }
            @MainActor func observeMenu() -> NativePresentedMenu.Proof? {
                let observed = menuObservation?.current(operation: op)
                confirmedMenu = earlyPopup == nil || earlyPopup == observed ? observed : nil
                return confirmedMenu
            }
            if let menuOrder { NativeWindowTrackingRegion.shared.observe(menuOrder.owner, window: menuOrder.document.id) }
            try await NativeMenuWindowOrder.dispatch(receipt: context.receipt, checkPossibleAction: menuOrder != nil, cleanup: {
                guard !earlyRestoreInvoked else { return }
                await menuOrder?.afterCompletedInput(context.receipt, operation: op, observed: confirmedMenu)
            }) {
                if request.kind == "action" {
                    let reads = context.access.windowReads
                    let original = reads != nil && name == kAXPressAction && !context.command.foreground
                        ? context.access.scopes.retainedWindowReadInput(documentScope.surface) : nil
                    let menu = name == kAXPressAction ? current.buttonMenu?() : nil
                    try context.access.objects.executeNativeExplicitAction(
                        node, request: request.value!, action: name, onDispatch: actionBoundary, onReturned: {})
                    // A completed addressed press can mutate the covered renderer before it publishes AX.
                    if let original { reads?.record(original, scope: documentScope.surface) }
                    if let menu {
                        try await CompleteNativeMenuPressPass.run(
                            windowID: menu.id, pid: menu.pid, receipt: context.receipt, evidence: nil,
                            deadline: op.deadline, check: {
                                try op.check(write: true)
                                try RequestDiagnostics.checkCancellation()
                            })
                    }
                } else {
                    @MainActor func action() throws {
                        try context.access.objects.executeNativeAction(
                            node, action: name, description: description, requirement: nil, diagnosticWindow: nil,
                            onDispatch: actionBoundary, onReturned: requestedActionReturned)
                    }
                    if let menuOrder, pendingObservation != nil {
                        do {
                            try await context.access.objects.executePendingMenuOpen(
                                node, onDispatch: checkedAction, onReturned: requestedActionReturned, whilePending: { isPending in
                                    guard let menuObservation else { return }
                                    let isActive: @MainActor () -> Bool = {
                                        isPending() && (try? op.check(write: true)) != nil
                                            && (try? RequestDiagnostics.checkCancellation()) != nil
                                    }
                                    earlyRestoreInvoked = await NativeMenuOpenObservation.restoreWhilePending(
                                        isPending: isActive, observe: {
                                            guard let rows = NativeUserWindowOrder.rows(),
                                                menuOrder.needsPendingMenuOrderRestoration(rows) else { return nil }
                                            return menuObservation.current(
                                                operation: op, sampledRows: rows, isActive: isActive)
                                        }, restore: { popup in
                                            earlyPopup = popup
                                            return await menuOrder.duringPendingMenuOpen(
                                                context.receipt, operation: op, observed: popup, isPending: isActive)
                                        })
                                })
                            context.receipt.dispatch = "dispatched"
                            if !earlyRestoreInvoked { _ = observeMenu() }
                        } catch {
                            try confirmMenuOpen(error, receipt: context.receipt, observe: observeMenu)
                        }
                    } else if confirmsMenuOpen {
                        try dispatchMenuOpen(receipt: context.receipt, observe: observeMenu, action: action)
                        if menuOrder?.supportsPendingMenuOpen == true, context.receipt.dispatch == "unknown" {
                            context.receipt.dispatch = "dispatched"
                            _ = observeMenu()
                        }
                    } else {
                        try action()
                    }
                }
            }
            return false
        }
    }
}
