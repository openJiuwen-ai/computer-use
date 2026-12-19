// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// DISPATCH: enter exactly the selected native delivery, preserving every input barrier and paired release.
@MainActor enum DispatchNativeClickPass {
    static func pointerCallbacks(
        markDispatch: @escaping @MainActor () throws -> Void, receipt: NativeExecutionReceipt,
        evidence: NativeClickEvidence
    ) -> (dispatch: @MainActor () throws -> Void, posted: @MainActor () -> Void) {
        (markDispatch, {
            // The guard can finish before the double-click interval is checked.
            // A synchronous post has entered and returned only at this callback.
            receipt.recordAccepted()
            evidence.markCall("posted")
            evidence.markReturned()
        })
    }

    static func run(
        _ plan: NativeClickPlan, boundary: NativeUnitBoundary, receipt: NativeExecutionReceipt,
        evidence: NativeClickEvidence, objects: any NativeControlObjectAccess,
        resolveWindow: () throws -> NativeFixedInputWindow? = { nil },
        preparation: NativeClickWindowPreparation? = nil,
        clickRead: NativeChromiumWindowRead.ClickScope? = nil,
        retainedWindowReadInput: (String) -> NativeChromiumWindowRead.Input? = { _ in nil },
        resolveCapture: (() throws -> NativeCapture.Input)? = nil
    ) async throws {
        let metric = RequestDiagnostics.metrics?.start(.clickDispatch)
        defer { metric?.end() }
        let guardOperation: @MainActor () throws -> Void = {
            try plan.operation.check(write: true)
            try RequestDiagnostics.checkCancellation()
        }
        @MainActor func actionBoundary() throws {
            // The document query is read-only. beforeDispatch samples live
            // scope after it, immediately before the action. Only the close
            // control consumes the checked relation during the query itself.
            if plan.offer.actionRequirement == .windowCloseButton {
                try boundary.checkConditions()
                guard case .action(let node, kAXPressAction, _) = plan.target else {
                    throw DriverError("the selected window close route has no AXPress", code: .invalidRequest)
                }
                let facts = try objects.nativeActionFacts(node)
                if plan.operation.request.windowCloseControl {
                    // The operation's fixed-window relation was checked above
                    // and is checked again by the dispatch barrier.
                    try facts.requireWindowClosePress(relationChecked: true)
                } else {
                    try facts.resolvingDocument(resolveWindow).requireWindowClosePress()
                }
            } else {
                try guardOperation()
            }
            var retained = plan.actionDocument
            if retained == nil, let scope = plan.documentScope, case .action(let node, let name, _) = plan.target,
                name == kAXPressAction
            {
                retained = try plan.operation.actionDocuments.context(scope) {
                    try objects.nativeActionFacts(node).resolvingDocument(resolveWindow).document
                }
            }
            let document = retained?.unit ?? plan.document
            try NativeActionDocumentPolicy.checkDispatch(
                document,
                required: plan.documentPreparation.windowSelectionRequired || retained?.selectionRequired == true,
                retained: retained)
            try boundary.beforeDispatch()
            evidence.markCall("nativeAction")
        }
        let (pointerBoundary, posted) = pointerCallbacks(
            markDispatch: boundary.markDispatchInFlight, receipt: receipt, evidence: evidence)
        let pointerDelivered: @MainActor () -> Void = { receipt.dispatch = "dispatched" }
        let pointerPreparation: @MainActor (String) throws -> Void = { step in
            try boundary.checkSelection()
            try RequestDiagnostics.checkCancellation()
            receipt.recordNonRepeatablePreparation(step)
        }
        var selectionResult: NativeElementControl.ActionResult?
        switch plan.target {
        case .capturedCell(let cell):
            selectionResult = try cell.select(capture: resolveCapture?(), check: guardOperation, dispatch: {
                try boundary.beforeDispatch()
                evidence.markCall("nativeSelection")
            }, returned: {
                receipt.recordAccepted()
                evidence.markReturned()
            })
        case .selection(let node, let contract):
            selectionResult = try objects.executeNativeSelection(
                node, contract: contract, originalWindow: resolveWindow,
                onDispatch: {
                    try boundary.beforeDispatch()
                    evidence.markCall("nativeSelection")
                }, onReturned: {
                    switch contract {
                    case .aquaChoice, .aquaCell: receipt.recordAccepted()
                    default: break
                    }
                    evidence.markReturned()
                })
        case .coordinateMenuPress(let press):
            guard let resolveCapture else {
                throw DriverError("coordinate menu Press lacks its original image", code: .invalidRequest)
            }
            try guardOperation()
            try press.requireCurrent(resolveCapture())
            try actionBoundary()
            // Reuse the same terminal AX dispatch as Element Press. A proven
            // already-open menu does not inherit menu-bar/document preparation.
            let status = AXMessaging.performAction(press.element, kAXPressAction as CFString)
            evidence.markReturned()
            guard status == .success else {
                throw DriverError("coordinate menu Press returned AX error \(status.rawValue); effect unknown, not retried",
                                  code: .executionUnknown, effect: .possible)
            }
            try await CompleteNativeMenuPressPass.run(
                windowID: press.windowID, pid: press.application.processIdentifier,
                receipt: receipt, evidence: evidence, deadline: plan.operation.deadline, check: guardOperation)
            if plan.operation.clickContract == "v3" { receipt.observeWindowLayout = true }
        case .action(let node, let name, let description):
            let reads = name == kAXPressAction && !plan.command.foreground ? clickRead : nil
            let popup = plan.operation.presentedPopupPress?.evidence
            let diagnosticWindow = plan.offer == .presentedPopupPress && popup?.applicationMenu == true
                ? popup?.window : nil
            var original: NativeChromiumWindowRead.Input?
            let ordinary = plan.operation.actionIntentOffers && plan.offer != .presentedPopupPress
            // Preparation may change menu tracking. Keep only the physical
            // presentation still observed immediately before this press.
            let menu = plan.buttonMenu?()
            try objects.executeNativeAction(
                node, action: name, description: description,
                requirement: plan.offer.actionRequirement ?? (ordinary ? .ordinaryElementClick : nil), diagnosticWindow: diagnosticWindow,
                onDispatch: {
                    try actionBoundary()
                    if let reads, reads.scope == plan.documentScope?.surface {
                        original = retainedWindowReadInput(reads.scope)
                    }
                },
                onReturned: {
                    if plan.operation.actionIntentOffers, plan.offer.actionRequirement == .windowCloseButton {
                        receipt.observationIntent = "closeWindow"
                    }
                    evidence.markReturned()
                })
            if name == kAXPressAction, plan.operation.clickContract == "v3" {
                receipt.observeWindowLayout = true
            }
            if let menu {
                try await CompleteNativeMenuPressPass.run(
                    windowID: menu.id, pid: menu.pid, receipt: receipt, evidence: evidence,
                    deadline: plan.operation.deadline, check: guardOperation)
            }
            // The completed press may precede publication of the renderer's new tree.
            if let reads, let original { reads.updates.record(original, scope: reads.scope) }
        case .menu(let unit, let node, let name, let description):
            let facts = try objects.nativeActionFacts(node)
            guard NativeAction.matches(facts.actions, name: name, description: description),
                  !plan.operation.actionIntentOffers || facts.ordinaryClickAction == name else {
                throw DriverError("the selected menu action declaration changed", code: .inputUnavailable)
            }
            try await unit.perform(
                action: name, opensMenu: false, check: boundary.checkConditions, onDispatch: { try actionBoundary() },
                onReturned: evidence.markReturned)
            if name == kAXPressAction, plan.operation.clickContract == "v3" {
                receipt.observeWindowLayout = true
            }
        case .menuPointer(let unit):
            try await unit.performPointer(
                plan.pointer!, check: boundary.checkConditions, guardOperation: guardOperation,
                onDispatch: pointerBoundary, onPosted: posted, onDelivered: pointerDelivered,
                onPreparation: receipt.recordPreparation,
                onCleanupUnknown: receipt.recordCleanupUnknown, onNativePreparation: evidence.record,
                willPostPointerPreparation: pointerPreparation)
        case .captured(let unit):
            try await unit.deliver(
                plan.pointer!, check: boundary.checkConditions, guardOperation: guardOperation,
                onDispatch: pointerBoundary, onPosted: posted,
                onCleanupUnknown: receipt.recordCleanupUnknown, delivery: plan.offer.delivery,
                onPreparation: receipt.recordPreparation, onNativePreparation: evidence.record,
                clickPreparation: preparation, willPostPointerPreparation: pointerPreparation,
                clickRead: clickRead, onPairedGestureDelivered: pointerDelivered)
        case .element(let unit):
            guard let preparation, preparation.elementGeometry != nil else {
                throw DriverError("the selected element click has no prepared point", code: .invalidRequest)
            }
            // Verify this same point before each event. Searching again here
            // could switch the ready candidate after preparation.
            try await unit.deliver(
                plan.pointer!, check: boundary.checkConditions, guardOperation: guardOperation,
                onDispatch: pointerBoundary, onPosted: posted,
                onCleanupUnknown: receipt.recordCleanupUnknown, delivery: plan.offer.delivery,
                onPreparation: receipt.recordPreparation, onNativePreparation: evidence.record,
                clickPreparation: preparation,
                willPostPointerPreparation: pointerPreparation,
                clickRead: clickRead, onPairedGestureDelivered: pointerDelivered)
        case .popupPointer(let unit):
            try await unit.deliver(
                plan.pointer!, check: boundary.checkConditions, onDispatch: pointerBoundary, onPosted: posted,
                onCleanupUnknown: receipt.recordCleanupUnknown, onPairedGestureDelivered: pointerDelivered)
        }
        receipt.dispatch = "dispatched"
        if let result = selectionResult {
            receipt.detail = result.detail
            receipt.confirmation = result.verified ? "confirmed" : "unavailable"
        } else {
            receipt.detail = "Click dispatched through the selected native delivery."
        }
        evidence.complete()
    }
}
