// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

struct NativeUnitBoundary {
    typealias Dispatch = @MainActor (_ finalReceiverCheck: @MainActor () throws -> Void) throws -> Void
    let checkConditions: @MainActor () throws -> Void
    var checkInitialConditions: (@MainActor () throws -> Void)? = nil
    /// Parent route supplies only this dispatch's explicit scope query.
    var keyboardDispatchCheck:
        @MainActor (@escaping @MainActor () throws -> [String]) -> (@MainActor () throws -> Void) = { _ in
            { throw DriverError("keyboard dispatch boundary adapter unavailable", code: .invalidRequest) }
        }
    let checkSelection: @MainActor () throws -> Void
    let markDispatchCheckingReceiver: Dispatch
    var markDispatchInFlight: @MainActor () throws -> Void { { try markDispatchCheckingReceiver {} } }
    let beforeDispatch: @MainActor () throws -> Void
    let checkHeldCapturedDrag: @MainActor () throws -> Void
    /// Same-actor guard/mark callbacks are consumed immediately by the chosen unit.
    @MainActor static func make(
        _ command: NativeUnitCommand, op: NativeOperation, resolved: ResolvedNativeTarget,
        receipt: NativeExecutionReceipt, access: NativeControlAccess
    ) throws -> NativeUnitBoundary {
        let contract = resolved.contract, binding = resolved.binding
        // Only a menu click can acquire a new native path during its own preparation.
        // Keep the original operation, application, surface and window for every check.
        var bound: [String: Any] {
            guard let menu = resolved.menuClick, menu.node != binding.node else { return command.target }
            var target = command.target
            target["node"] = menu.node
            return target
        }
        @MainActor func checkBoundaryScope(_ sample: () throws -> [String]) throws {
            try op.check(write: true)
            let blocked = try sample()
            guard blocked.isEmpty else {
                throw DriverError("A modal dialog now blocks the requested target.", code: .blockedByModal)
            }
            try access.scopes.checkContainment(bound, within: resolved.menuClick?.within ?? contract.within, op: op)
            try access.scopes.checkActuator(bound, actuator: contract.actuator, op: op)
            if op.request.windowCloseControl, !op.inputStarted {
                try access.scopes.checkWindowCloseControl(
                    original: op.target, target: bound, recoverable: op.request.windowCloseControlRecovery)
            }
            try op.check(write: true)
            try RequestDiagnostics.checkCancellation()
        }
        let sampleScope: @MainActor () throws -> [String]
        var checkInitialConditions: (@MainActor () throws -> Void)?
        if let popup = op.presentedPopupPress {
            sampleScope = {
                try popup.requireCurrent(bound)
                return []
            }
        } else if let pointerScope = try contract.click?.popupScope(
            command, resolved: resolved, intent: op.request, scopes: access.scopes
        ) {
            sampleScope = pointerScope
        } else {
            sampleScope = {
                try access.scopes.inputBinding(bound, input: true, addressedAction: contract.addressedAction).blocked
            }
            // ResolveNativeTargetPass just checked this exact binding including
            // membership. Nothing from admission authorizes a later preparation
            // or dispatch. Those boundaries always invoke sampleScope again.
            checkInitialConditions = { try checkBoundaryScope { resolved.binding.blocked } }
        }
        let checkBoundary: @MainActor () throws -> Void = { try checkBoundaryScope(sampleScope) }
        let checkSelection: @MainActor () throws -> Void = {
            try access.contracts.selectionBasis(op.token).check(
                contract.basis,
                scope: string(binding.wire["surface"], label: "surface"))
        }
        @MainActor func markDispatch(_ finalReceiverCheck: @MainActor () throws -> Void) throws {
            try op.check(write: true)
            if receipt.dispatch == "notDispatched" { try checkSelection() }
            // Selection dependencies may call into the target. A keyboard route
            // checks its live endpoint after those reads and before recording a down.
            try op.recordInputDispatch {
                try finalReceiverCheck()
                try RequestDiagnostics.checkCancellation()
            }
            receipt.dispatch = "unknown"
            receipt.appChangeInputBaseline = op.appChangeInputBaseline
            access.recordEffect()
        }
        let beforeDispatch: @MainActor () throws -> Void = {
            try checkBoundary()
            try markDispatch {}
        }
        return NativeUnitBoundary(
            checkConditions: checkBoundary, checkInitialConditions: checkInitialConditions,
            keyboardDispatchCheck: { sample in { try checkBoundaryScope(sample) } },
            checkSelection: checkSelection, markDispatchCheckingReceiver: markDispatch,
            beforeDispatch: beforeDispatch, checkHeldCapturedDrag: {
                try checkBoundaryScope { try access.captures.inputScope(bound, continuingDrag: true).blocked }
            })

    }
}
