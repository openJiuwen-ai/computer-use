// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// One admitted click attempt. Candidate selection and any later attempt stay
/// in the public Gate; this native boundary never changes the selected delivery.
@MainActor enum NativeClickPipeline {
    enum ContextClickTarget {
        case element(NativeElementPointerUnit)
        case captured(NativePointerUnit)
    }

    static func addressedContextClickTarget(
        _ plan: NativeClickPlan, contract: NativePrimitiveContract
    ) -> ContextClickTarget? {
        guard plan.pointer?.button == "right", plan.pointer?.count == 1,
            plan.offer.delivery == .windowDirected, !plan.command.foreground,
            contract.actuator == nil, contract.receiver == nil,
            NSDictionary(dictionary: plan.operation.target).isEqual(to: plan.command.target)
        else { return nil }
        switch plan.target {
        case .element(let unit) where unit.member == nil && plan.command.target["node"] is String:
            return .element(unit)
        case .captured(let unit) where plan.command.target["capture"] is String:
            return .captured(unit)
        default: return nil
        }
    }

    static func run(
        _ command: NativeUnitCommand, resolved: ResolvedNativeTarget, operation: NativeOperation, step: Int64,
        boundary: NativeUnitBoundary, receipt: NativeExecutionReceipt, access: NativeControlAccess
    ) async {
        let evidence = receipt.click!
        operation.activityRow = nil
        defer {
            if receipt.dispatch == "dispatched", receipt.cleanup == "complete", let row = operation.activityRow {
                SyntheticFocusCoordinator.shared.settled(row)
            }
            operation.activityRow = nil
        }
        if let offer = resolved.contract.click { evidence.select(offer.routeFamily) }
        do {
            let plan = try ResolveNativeClickPlanPass.run(
                command, resolved: resolved, op: operation, step: step, access: access)
            var presentationElement: AXUIElement?
            var presentationService: NativeProcessIdentity?
            let execute: @MainActor () async throws -> Void = {
                var preparation = try await NativeInputActivity.$stage.withValue(.preparation) {
                    if case .action(_, let name, _) = plan.target, plan.offer != .presentedPopupPress {
                        try await access.settlePendingWebPress(
                            command.target, action: name, check: boundary.checkConditions)
                    }
                    return try await NativeClickPreparationPipeline.run(
                        plan, boundary: boundary, receipt: receipt, evidence: evidence, objects: access.objects,
                        activity: access.scopes.retainedWriteActivity(command.target))
                }
                if try await NativeForegroundRestorationScope.current?.returnBeforeBackgroundInput() == true,
                    let row = operation.activityRow, let pointer = preparation?.pointer,
                    row.process.pid == pointer.window.pid, row.point.window == pointer.window.id,
                    let window = pointer.nativeWindow {
                    preparation?.preparedClick = .restoredLocalRow(row: row.row, window: window)
                }
                if let source = preparation?.preparedClick?.presentationSource {
                    presentationElement = source.element
                    presentationService = source.process
                }
                @MainActor func observeBeforeInput() {
                    if let scope = NativeForegroundRestorationScope.current {
                        let input: NativeForegroundRestorationScope.DirectedInput
                        if let context = plan.actionContext as? NativeApplicationContextUnit,
                           case .dialog = context.use, let window = context.commandWindow {
                            input = .dialogPress(window)
                        } else {
                            input = .click(window: preparation?.pointer.window.id)
                        }
                        scope.willDispatchInput(preparedServicePID: presentationService?.pid,
                                                directed: plan.command.foreground ? nil : input)
                        if !plan.command.foreground { operation.clickForegroundScope = scope }
                    }
                    if presentationService == nil, NativeForegroundRestorationScope.current?.shouldInspectBackgroundResult == true {
                        switch plan.target {
                        case .action, .selection, .popupPointer:
                            presentationElement = access.scopes.retainedForegroundSource(command.target)?.element
                        case .capturedCell(let cell): presentationElement = cell.cell
                        case .coordinateMenuPress(let press): presentationElement = press.element
                        case .menu(let unit, _, _, _), .menuPointer(let unit): presentationElement = unit.element
                        case .element(let unit): presentationElement = unit.member ?? unit.element
                        case .captured(let unit):
                            if let start = plan.pointer?.start, let point = try? unit.point(start) {
                                // The optional opener probe must leave the business click its budget.
                                let root = AXUIElementCreateApplication(unit.application.processIdentifier)
                                let remaining = (RequestDiagnostics.deadline ?? .infinity) - ProcessInfo.processInfo.systemUptime
                                if remaining > 0.05, AXUIElementSetMessagingTimeout(root, 0.05) == .success {
                                    presentationElement = NativeInputWindowQuery.pointHit(at: point, in: root).element
                                }
                            }
                        }
                    }
                }
                if let prepare = preparation?.preparePointerContext {
                    // Claim the current desktop after target resolution and before positioning.
                    preparation?.preparePointerContext = {
                        observeBeforeInput()
                        try await prepare()
                    }
                } else { observeBeforeInput() }
                let contextTarget = addressedContextClickTarget(plan, contract: resolved.contract)
                let menuOrder: NativeMenuWindowOrder?
                switch contextTarget {
                case .element(let contextTarget):
                    menuOrder = NativeMenuWindowOrder.captureAddressedContextClick(
                        app: contextTarget.application, element: contextTarget.element, window: contextTarget.window)
                case .captured(let contextTarget):
                    menuOrder = NativeMenuWindowOrder.captureCapturedContextClick(contextTarget)
                case nil:
                    menuOrder = plan.offer == .presentedPopupPress
                        ? nil : NativeMenuWindowOrder.capture(plan, scopes: access.scopes)
                }
                if contextTarget == nil, let menuOrder {
                    NativeWindowTrackingRegion.shared.observe(menuOrder.owner, window: menuOrder.document.id)
                }
                let checkPossibleAction: Bool
                if case .action = plan.target { checkPossibleAction = menuOrder != nil } else { checkPossibleAction = false }
                try await NativeMenuWindowOrder.dispatch(receipt: receipt, checkPossibleAction: checkPossibleAction, cleanup: {
                    if contextTarget != nil, receipt.dispatch != "dispatched" { return }
                    await menuOrder?.afterCompletedInput(receipt, operation: operation)
                }) {
                    try await NativeClickEvidence.$pointerTransport.withValue(evidence) {
                        try await DispatchNativeClickPass.run(
                            plan, boundary: boundary, receipt: receipt, evidence: evidence, objects: access.objects,
                            resolveWindow: { try access.scopes.fixedInputWindow(.live(command.target)) },
                            preparation: preparation,
                            clickRead: (command.target["surface"] as? String).flatMap { scope in
                                access.windowReads.map { .init(scope: scope, updates: $0, operation: operation) }
                            },
                            retainedWindowReadInput: access.scopes.retainedWindowReadInput,
                            resolveCapture: { try access.captures.input(command.target) })
                    }
                }
            }
            let application: NSRunningApplication?
            switch plan.target {
            case .element(let unit): application = unit.application
            case .captured(let unit): application = unit.application
            case .menu(let unit, _, _, _): application = unit.application
            case .menuPointer(let unit): application = unit.application
            case .capturedCell(let cell): application = cell.application
            case .coordinateMenuPress(let press): application = press.application
            case .action, .selection, .popupPointer:
                application = access.scopes.retainedForegroundSource(command.target)?.application
            }
            if let application {
                try await NativeForegroundRestorationScope.perform(
                    target: BackgroundTarget(application), onPreparation: receipt.recordPreparation,
                    onCleanupUnknown: receipt.recordCleanupUnknown, afterInput: true,
                    inputState: {
                        receipt.dispatch == "notDispatched" ? .notDispatched
                            : receipt.dispatch == "dispatched" ? .completed : .uncertain
                    }, presentation: {
                        if let presentationService, NativeProcessIdentity.read(presentationService.pid) != presentationService {
                            return .unknown
                        }
                        return try NativeForegroundResult.presentation(
                            presentationElement, pid: presentationService?.pid ?? application.processIdentifier,
                            preparedService: presentationService != nil)
                    }, body: execute)
            } else {
                try await execute()
            }
        } catch {
            var failure = error
            if let observation = error as? NativeTogglePress.Unconfirmed {
                do {
                    if let result = try await ConfirmNativeToggleEffectPass.run(observation, boundary: boundary) {
                        receipt.dispatch = "dispatched"
                        receipt.detail = result.detail
                        receipt.confirmation = "confirmed"
                        evidence.complete()
                        return
                    }
                } catch { failure = error }
            }
            BuildNativeClickFailurePass.run(
                failure, command: command, operation: operation, offer: resolved.contract.click,
                receipt: receipt, evidence: evidence)
        }
    }

    static func failResolution(
        _ error: Error, command: NativeUnitCommand, operation: NativeOperation,
        receipt: NativeExecutionReceipt
    ) {
        BuildNativeClickFailurePass.run(
            error, command: command, operation: operation, offer: nil, receipt: receipt,
            evidence: receipt.click!)
    }
}
