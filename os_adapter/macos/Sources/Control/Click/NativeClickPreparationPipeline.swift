// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// Explicit preparation composition for the fixed selected delivery. No
/// attempt loop, cross-delivery selection or fresh request deadline lives here.
@MainActor enum NativeClickPreparationPipeline {
    /// A route sampled as ready may lose foreground before execution. Its
    /// retained requirement still excludes local background preparation.
    static func requireBackgroundPreparation(
        _ requirement: NativePointerReadiness.Requirement, requiresForegroundGeometry: Bool = false
    ) throws {
        guard requirement != .foregroundWindowPoint && !requiresForegroundGeometry else {
            throw NativePreparationUnavailable(
                description: "the original point needs foreground preparation; no background preparation was sent")
        }
    }

    static func needsExposedReceiverPreparation(
        offer: NativeClickContract, wheelExposed: Bool, receiverNeeded: Bool
    ) -> Bool {
        (offer.clippedLeaf != nil || wheelExposed) && receiverNeeded
    }

    @discardableResult static func run(
        _ plan: NativeClickPlan, boundary: NativeUnitBoundary, receipt: NativeExecutionReceipt,
        evidence: NativeClickEvidence, objects: any NativeControlObjectAccess, activity: (any NativeApplicationContextInput)?
    ) async throws -> NativeClickWindowPreparation? {
        let metric = RequestDiagnostics.metrics?.start(.clickPreparation)
        defer { metric?.end() }
        func checkDocumentAction() throws {
            try boundary.checkConditions()
            if case .action(let node, let name, let description) = plan.target {
                let facts = try objects.nativeActionFacts(node)
                guard NativeAction.matches(facts.actions, name: name, description: description) else {
                    throw DriverError("the selected action changed during document preparation", code: .staleTarget)
                }
            }
            try boundary.checkConditions()
        }
        switch plan.target {
        case .action, .selection, .capturedCell:
            if let context = plan.actionContext {
                if plan.qtPopupOpener == nil {
                    try await PrepareNativeActionContextPass.run(
                        context, plan: plan, boundary: boundary, receipt: receipt, evidence: evidence, objects: objects)
                }
            } else if !plan.command.foreground && plan.offer != .presentedPopupPress {
                try await NativeApplicationContextUnit.prepareObjectWrite(activity, op: plan.operation, receipt: receipt)
            }
        case .captured, .element: break // Prepare against the resolved business point below.
        case .menu, .menuPointer, .coordinateMenuPress, .popupPointer: break // Keep the open presentation.
        }
        // Local application activity can restore another key/main document.
        // Record it before the shared document preparation checks current focus.
        if let retained = plan.actionDocument { try retained.observe() }
        if let document = plan.document,
            plan.documentPreparation.windowSelectionRequired || plan.actionDocument?.selectionRequired == true
        {
            try await NativeDocumentActionPreparationPipeline.run(
                document, check: checkDocumentAction, onPreparation: receipt.recordPreparation,
                onNativePreparation: evidence.record, onWait: evidence.recordWait)
        }
        if case .exposedTextRow(let row) = plan.offer.actionRequirement {
            try await row.prepare(operation: plan.operation, boundary: boundary, receipt: receipt, evidence: evidence)
        }
        // Qt's native popup is created by the requested action. Establish local
        // activity after any document/foreground restitution that could undo it.
        if let context = plan.actionContext, plan.qtPopupOpener != nil {
            try await PrepareNativeActionContextPass.run(
                context, plan: plan, boundary: boundary, receipt: receipt, evidence: evidence, objects: objects)
        }
        if case .menu(let unit, _, _) = plan.target {
            // The existing menu preparation owns a composed native focus/menu
            // sequence. Keep that composition visible at the parent pipeline.
            try await unit.prepare(
                check: boundary.checkConditions, onPreparation: receipt.recordPreparation,
                onCleanupUnknown: receipt.recordCleanupUnknown, onNativePreparation: evidence.record,
                onFocusOutcome: evidence.observe, observeOutcome: true, recoverCommand: true)
        }
        switch plan.target {
        case .captured, .element: break
        default: return nil
        }
        var preparedClick: NativePointerRecipient.PreparedClick?
        var preparePointerContext: (@MainActor () async throws -> Void)?
        var preparedBusinessPoint = false
        func prepareReceiver(_ preparation: NativeClickWindowPreparation) async throws {
            preparePointerContext = nil
            if preparation.kind == .click { preparedBusinessPoint = true }
            if !preparation.needed {
                // A ready window address says nothing about first-click handling.
                // Let a specific content receiver establish its window first.
                if plan.offer.delivery == .windowDirected, !plan.command.foreground, preparation.kind == .click {
                    let handled = try await prepareContentWindow(
                        preparation, plan: plan, boundary: boundary, receipt: receipt, evidence: evidence, preparedClick: &preparedClick)
                    if !handled {
                        let context = preparation.pointer.clickApplicationContext
                        if preparation.pointer.pointerRequirement == .addressedWindow {
                            // The window can accept the pair even when its content consumes a cold first press.
                            // Activity can change the receiving window's initial pointer position.
                            preparePointerContext = {
                                if try await NativeApplicationContextUnit.prepareObjectWrite(
                                    context, op: plan.operation, receipt: receipt) == .posted {
                                    _ = try await NativeForegroundRestorationScope.current?.returnBeforeBackgroundInput()
                                }
                            }
                        } else {
                            try await NativeApplicationContextUnit.prepareObjectWrite(context, op: plan.operation, receipt: receipt)
                        }
                    }
                }
                return
            }
            switch plan.offer.delivery {
            case .windowDirected:
                let pointer = preparation.pointer
                try requireBackgroundPreparation(
                    pointer.pointerRequirement, requiresForegroundGeometry: plan.offer.requiresForegroundGeometry)
                try pointer.validateWindowIdentity()
                if try await prepareContentWindow(preparation, plan: plan, boundary: boundary, receipt: receipt,
                                                  evidence: evidence, preparedClick: &preparedClick) {
                    return
                }
                do {
                    let outcome = try await NativeFocusPipeline.prepare(
                        BackgroundTarget(pointer.application), window: pointer.window,
                        nativeWindow: pointer.nativeWindow, needsKeyWindow: preparation.kind != .scroll,
                        onPreparation: receipt.recordPreparation,
                        onCleanupUnknown: receipt.recordCleanupUnknown, beforeAction: boundary.checkConditions,
                        onNativePreparation: evidence.record, observeOutcome: true)
                    evidence.observe(outcome)
                } catch let error as DriverError where error.code == .inputUnavailable {
                    throw NativePreparationUnavailable(description: error.description)
                }
            case .objectAction, .objectSelection: break
            }
        }
        func exposeWithWheel() async throws -> Bool {
            if let preparation = try SampleNativeClickPreparationPass.run(plan, boundary: boundary) {
                try await prepareReceiver(preparation)
            }
            return try await NativeClickExposurePipeline.run(plan, boundary: boundary, receipt: receipt, evidence: evidence)
        }
        var wheelExposed = false
        if let cover = plan.offer.coveringSibling, case .element(let unit) = plan.target {
            try NativeCoveredWindowClick.prepare(cover, unit, boundary: boundary, receipt: receipt, evidence: evidence)
        } else if let cover = plan.offer.coveringSibling, case .captured(let pointer) = plan.target, let pixels = plan.pointer?.start {
            try NativeCoveredWindowClick.prepareCaptured(cover, pointer, pixels: pixels, boundary: boundary,
                                                        receipt: receipt, evidence: evidence)
        } else if let clippedLeaf = plan.offer.clippedLeaf, case .element(let unit) = plan.target {
            let exposed = try await clippedLeaf.reveal(
                unit, operation: plan.operation, boundary: boundary, receipt: receipt, evidence: evidence)
            if !exposed { wheelExposed = try await exposeWithWheel() }
        } else if !plan.operation.requiresRevealedLeafHit(plan.command.target, within: plan.within) {
            wheelExposed = try await exposeWithWheel()
        }
        try ConfirmNativeClickPreparationPass.run(boundary)
        var current = try SampleNativeClickPreparationPass.run(plan, boundary: boundary, afterPreparation: true)
        if let preparation = current, !preparedBusinessPoint || needsExposedReceiverPreparation(
                offer: plan.offer, wheelExposed: wheelExposed, receiverNeeded: preparation.needed)
        {
            // Exposure can change the control receiver. Only now prepare the
            // actual click, retaining the original target and request.
            try await prepareReceiver(preparation)
            current = try SampleNativeClickPreparationPass.run(plan, boundary: boundary, afterPreparation: true)
        }
        if current?.needed == true {
            throw NativePreparationUnavailable(
                description: "selected click delivery remains unprepared; requested input was not sent")
        }
        current?.preparedClick = preparedClick
        current?.preparePointerContext = preparePointerContext
        return current
    }

    /// A native row or embedded WebKit control can receive the cold-window
    /// pair at the host without its content handling the first press.
    private static func prepareContentWindow(
        _ preparation: NativeClickWindowPreparation, plan: NativeClickPlan, boundary: NativeUnitBoundary,
        receipt: NativeExecutionReceipt, evidence: NativeClickEvidence, preparedClick: inout NativePointerRecipient.PreparedClick?
    ) async throws -> Bool {
        let pointer = preparation.pointer
        guard preparation.kind == .click, plan.pointer?.button == "left", plan.pointer?.count == 1,
            let window = pointer.nativeWindow else { return false }
        switch plan.target {
        case .element where pointer.pointerRequirement == .contentReceiver || pointer.pointerRequirement == .addressedWindow: break
        case .captured where pointer.pointerRequirement == .addressedWindow: break
        default: return false
        }
        let target = BackgroundTarget(pointer.application)
        let root = AXUIElementCreateApplication(pointer.window.pid)
        guard !target.isForeground else { return false }
        let active = AXAccess.read(root, kAXFrontmostAttribute).value as? Bool
        let cold = active == false
        let coordinator = SyntheticFocusCoordinator.shared
        let tracking = target.capturedProcessIdentity.map { coordinator.watchesOwnedRow($0) } == true
        let preparedKey: Bool
        let handoff: NativeKeyboardTitleActivation.PreviousKey?
        if active == true, let key = NativeKeyboardTitleActivation.reportedPointerWindow(root, original: window, mapping: pointer.window) {
            preparedKey = key == pointer.window.id && !preparation.needed
                && coordinator.isCurrent(target, window: pointer.window, needsKeyWindow: true)
            handoff = key == pointer.window.id ? nil : .pointerWindow(key)
        } else {
            preparedKey = false
            handoff = nil
        }
        guard cold || tracking || handoff != nil,
            let hit = NativeInputWindowQuery.pointHit(at: preparation.point, application: pointer.window.pid).element
        else { return preparedKey }
        let process: NativeProcessIdentity
        let localRow: AXUIElement?
        let sameContent: (AXUIElement) -> Bool
        if let row = NativeRowClickReceiver.row(for: hit, in: window, pid: pointer.window.pid),
            let host = target.capturedProcessIdentity
        {
            if case .element(let unit) = plan.target {
                for bound in [unit.element, unit.member].compactMap({ $0 }) where !CFEqual(hit, bound) && !CFEqual(row, bound) {
                    guard let boundRow = NativeRowClickReceiver.row(for: bound, in: window, pid: host.pid),
                          CFEqual(boundRow, row) else { return false }
                }
            }
            plan.operation.activityRow = .init(process: host, row: row, point: .init(window: pointer.window.id,
                x: preparation.point.x - pointer.window.frame.minX, y: preparation.point.y - pointer.window.frame.minY))
            guard cold || handoff != nil else { return tracking && active == true && !preparation.needed }
            process = host
            localRow = row
            sameContent = { node in
                NativeRowClickReceiver.row(for: node, in: window, pid: host.pid).map { CFEqual($0, row) } == true
            }
        } else {
            guard cold || handoff != nil else { return preparedKey }
            let hitRole = AXAccess.read(hit, kAXRoleAttribute).value as? String
            let bound: AXUIElement? = if case .element(let unit) = plan.target { unit.member ?? unit.element } else { nil }
            if cold, !preparation.needed, SyntheticFocusEvents.compatibilityEnabled,
               let control = try NativePointerRecipient.clickNeedingHostActivity(
                    hit: hit, hitRole: hitRole, bound: bound, retained: preparation.elementGeometry?.serviceRecipient,
                    root: window, host: pointer.window, at: preparation.point) {
                // Prepare the presenter only. The service owns the requested
                // press. Carry the bound control forward only if preparation ran.
                var posted = false
                _ = try await NativeApplicationContextUnit(application: pointer.application).prepare(
                    requirement: .pointerActivity(pointer.window.id), check: {
                        try boundary.checkConditions()
                        try pointer.validateWindowIdentity()
                    }, onPreparation: receipt.recordNonRepeatablePreparation, onCleanupUnknown: receipt.recordCleanupUnknown,
                    onNativePreparation: { effect in
                        evidence.record(effect)
                        if effect.kind == .focusNotification && effect.phase == .returned { posted = true }
                    })
                if posted { preparedClick = control }
                return posted
            }
            guard hitRole == kAXButtonRole || NativeKeyboardTextEntry.read(hit)?.isPlainTextControl == true,
                let provider = NativeSelectedTextProviderQualification.sampleSystemWebContent(
                    element: hit, presenterPID: pointer.window.pid),
                let area = BackgroundEvents.hostedWebArea(hit, in: pointer.window, actual: provider.process.pid)
            else { return false }
            if case .element(let unit) = plan.target,
               pointer.pointerRequirement != .contentReceiver || unit.member != nil || !CFEqual(hit, unit.element) { return false }
            process = provider.process
            localRow = nil
            sameContent = { node in
                CFEqual(node, hit) && BackgroundEvents.hostedWebArea(node, in: pointer.window, actual: process.pid)
                    .map { CFEqual($0, area) } == true
            }
        }
        func check() throws {
            try boundary.checkConditions()
            guard NativeProcessIdentity.read(process.pid) == process,
                BackgroundEvents.accessibilityProcessID(hit) == process.pid else {
                throw DriverError("the original click receiver changed during title preparation", code: .staleTarget)
            }
        }
        let prepared = try await NativeFocusPipeline.prepareKeyboardTitle(
            target, window: pointer.window, element: window, previousKeyWindow: handoff, contentPoint: preparation.point, check: check,
            onPreparation: receipt.recordPreparation, onNonRepeatablePreparation: receipt.recordNonRepeatablePreparation,
            onCleanupUnknown: receipt.recordCleanupUnknown, onNativePreparation: evidence.record)
        if case .foregroundRestored = prepared, let localRow {
            // Restitution invalidates the title's key-window evidence. Carry
            // the original row to the first mouseDown for a live hit check.
            preparedClick = .restoredLocalRow(row: localRow, window: window)
            return true
        }
        if try prepared.keyWindowPrepared {
            try check()
            guard let currentWindow = AXAccess.element(root, kAXFocusedWindowAttribute), CFEqual(currentWindow, window) else {
                throw NativePreparationUnavailable(description: "the original window is not ready after title preparation")
            }
        } else {
            // AppKit may discard a row selection while the application is
            // inactive. An independently addressed row can consume its first
            // press with local application activity alone, even without a key
            // window. Never press an actionable title to establish that state.
            guard localRow != nil, cold, !preparation.needed else { return false }
            let activity = try await NativeApplicationContextUnit(application: pointer.application).prepare(
                requirement: .pointerActivity(pointer.window.id), check: check,
                onPreparation: receipt.recordNonRepeatablePreparation, onCleanupUnknown: receipt.recordCleanupUnknown,
                onNativePreparation: evidence.record)
            guard activity == .activityObserved || activity == .posted else { return false }
            try check()
        }
        guard sameContent(hit) else {
            throw NativePreparationUnavailable(description: "the original click content changed during preparation")
        }
        if case .captured = plan.target, let start = plan.pointer?.start {
            let current = try pointer.resolvingCaptureTranslation()
            let point = try current.point(start)
            guard let currentHit = NativeInputWindowQuery.pointHit(at: point, application: current.window.pid).element,
                sameContent(currentHit) else {
                throw NativePreparationUnavailable(description: "the original image point changed receiver during window preparation")
            }
        }
        return true
    }
}
