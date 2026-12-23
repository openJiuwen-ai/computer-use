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
                                // This runs after the click pipeline's normal preparation
                                // boundary. Settle its own foreground effects here, before
                                // revalidating the recipient and positioning the pointer.
                                try await NativeApplicationContextUnit.prepareObjectWrite(
                                    context, op: plan.operation, receipt: receipt)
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
        var stage: SampleNativeClickPreparationPass.Stage = .afterPreparation
        func exposeWithWheel() async throws -> Bool {
            let initial = try SampleNativeClickPreparationPass.run(plan, boundary: boundary)
            if let preparation = initial {
                try await prepareReceiver(preparation)
            }
            let exposure = try await NativeClickExposurePipeline.run(
                plan, boundary: boundary, receipt: receipt, evidence: evidence)
            if case .scrolled = exposure { return true }
            if let initial, initial.kind == .click, !initial.needed, plan.pointer?.count == 1,
                plan.offer.delivery == .windowDirected, !plan.command.foreground,
                let viewport = exposure.unpreparedViewport(receipt, evidence)
            {
                stage = .sameWindow(viewport)
            }
            return false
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
        var current = try SampleNativeClickPreparationPass.run(plan, boundary: boundary, stage: stage)
        if let preparation = current, !preparedBusinessPoint || needsExposedReceiverPreparation(
                offer: plan.offer, wheelExposed: wheelExposed, receiverNeeded: preparation.needed)
        {
            // Exposure can change the control receiver. Only now prepare the
            // actual click, retaining the original target and request.
            try await prepareReceiver(preparation)
            current = try SampleNativeClickPreparationPass.run(plan, boundary: boundary, stage: .afterPreparation)
        }
        if current?.needed == true {
            throw NativePreparationUnavailable(
                description: "selected click delivery remains unprepared; requested input was not sent")
        }
        current?.preparedClick = preparedClick
        current?.preparePointerContext = preparePointerContext
        return current
    }

    static func markerCoversPress(_ point: CGPoint, role: String?, frame: CGRect?) -> Bool {
        // WebKit may resolve the nearest text instead of the object under
        // the mouse. Its own bounds must cover the original image point.
        guard let role, role != "AXWebArea", role != kAXScrollBarRole,
            let frame, !frame.isEmpty, !frame.isInfinite else { return false }
        return frame.contains(point)
    }

    private static func parameter(_ element: AXUIElement, _ name: String, _ value: CFTypeRef) -> CFTypeRef? {
        var raw: CFTypeRef?
        let status = AXMessaging.optionalObservation(element, unavailable: AXError.cannotComplete) {
            AXUIElementCopyParameterizedAttributeValue(element, name as CFString, value, &raw)
        }
        return status == .success ? raw : nil
    }

    private static func markerAtPress(_ element: AXUIElement, at point: CGPoint) -> (AXTextMarker, AXUIElement)? {
        var location = point
        guard let position = AXValueCreate(.cgPoint, &location),
            let marker = parameter(element, "AXTextMarkerForPosition", position), CFGetTypeID(marker) == AXTextMarkerGetTypeID(),
            let raw = parameter(element, "AXUIElementForTextMarker", marker), CFGetTypeID(raw) == AXUIElementGetTypeID()
        else { return nil }
        return (unsafeDowncast(marker, to: AXTextMarker.self), unsafeDowncast(raw, to: AXUIElement.self))
    }

    private static func contentAtRoot(_ area: AXUIElement, at point: CGPoint) -> Bool {
        // A marker owner can identify empty DOM boxes omitted from AX
        // children. It never becomes the recipient of the pointer event.
        guard let (_, member) = markerAtPress(area, at: point) else { return false }
        return !CFEqual(member, area) && markerCoversPress(
            point, role: AXAccess.read(member, kAXRoleAttribute).value as? String, frame: AXAccess.frame(member))
    }

    static func webClickReceiver(
        captured: Bool, cold: Bool, needsWindow: Bool, role: String?, selected: () -> Bool = { false },
        rootContent: () -> Bool = { false },
        sample: (_ includeSignedCopy: Bool) -> NativeSelectedTextProviderQualification.WebContentIdentity?
    ) -> (process: NativeProcessIdentity, activity: NativeApplicationContextUnit.Requirement?)? {
        // WebKit decides acceptsFirstMouse for the view. Scrollbars (often
        // hit as just AXWebArea) and selected text can process the initial
        // press without focusing the page. Keep those pointer pairs intact.
        let titleControl = [kAXButtonRole, kAXTextFieldRole, kAXTextAreaRole].contains(role)
        let allowActivity = captured && cold && !needsWindow && role != nil && role != kAXScrollBarRole
        guard titleControl || allowActivity, let provider = sample(allowActivity) else { return nil }
        if role == "AXWebArea", !rootContent() { return nil }
        if role == kAXStaticTextRole, selected() { return nil }
        if titleControl, let installed = provider.installed { return (installed.process, nil) }
        return allowActivity ? (provider.process, .optional) : nil
    }

    static func pressedSelectedText(
        at point: CGPoint, intersection: CFTypeRef?,
        position: (CFRange, CGRect) -> Int? = { _, _ in nil }, bounds: (CFTypeRef) -> CFTypeRef?
    ) -> Bool {
        // The document selection can span multiple paragraphs. Its bounding
        // box can cover unselected text in the first or last run. Query only
        // the intersection with this run, using its original UTF-16 offsets.
        var range = CFRange(), rect = CGRect.zero
        guard let intersection, CFGetTypeID(intersection) == AXValueGetTypeID(),
            AXValueGetValue(unsafeDowncast(intersection, to: AXValue.self), .cfRange, &range),
            range.location >= 0, range.length > 0, range.location <= Int.max - range.length,
            let raw = bounds(intersection), CFGetTypeID(raw) == AXValueGetTypeID(),
            AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cgRect, &rect)
        else { return false }
        guard !rect.isEmpty, !rect.isInfinite, rect.contains(point) else { return false }
        // A wrapped text run can still include an unselected prefix or suffix
        // inside its box. At either boundary the nearest caret can belong to
        // the selected glyph, so only exclude points strictly outside.
        guard range.length > 1, let offset = position(range, rect) else { return true }
        return offset >= range.location && offset <= range.location + range.length
    }

    private static func positionInWrappedRun(
        _ element: AXUIElement, at point: CGPoint, range: CFRange, rect: CGRect
    ) -> Int? {
        var first = CFRange(location: range.location, length: 0), caret = CGRect.zero
        guard let index = AXValueCreate(.cfRange, &first),
            let raw = parameter(element, kAXBoundsForRangeParameterizedAttribute, index),
            CFGetTypeID(raw) == AXValueGetTypeID(),
            AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cgRect, &caret),
            caret.height > 0, rect.height > caret.height,
            let (marker, owner) = markerAtPress(element, at: point), CFEqual(owner, element),
            let extent = parameter(element, "AXTextMarkerRangeForUIElement", element),
            CFGetTypeID(extent) == AXTextMarkerRangeGetTypeID()
        else { return nil }
        let start = AXTextMarkerRangeCopyStartMarker(unsafeDowncast(extent, to: AXTextMarkerRange.self))
        let span = AXTextMarkerRangeCreate(nil, start, marker)
        guard let length = parameter(element, "AXLengthForTextMarkerRange", span) as? NSNumber,
            CFGetTypeID(length) != CFBooleanGetTypeID(), let offset = Int(length.stringValue),
            offset > 0 || offset == 0 && CFEqual(start, marker)
        else { return nil }
        return offset
    }

    private static func pressedSelectedText(_ element: AXUIElement, at point: CGPoint) -> Bool {
        pressedSelectedText(
            at: point, intersection: AXAccess.read(element, "AXIntersectionWithSelectionRange").value,
            position: { positionInWrappedRun(element, at: point, range: $0, rect: $1) },
            bounds: { parameter(element, kAXBoundsForRangeParameterizedAttribute, $0) })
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
        let captured: Bool
        switch plan.target {
        case .element where pointer.pointerRequirement == .contentReceiver || pointer.pointerRequirement == .addressedWindow:
            captured = false
        case .captured where pointer.pointerRequirement == .addressedWindow: captured = true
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
            if active == true, !preparation.needed, pointer.pointerRequirement == .addressedWindow,
                !tracking, SyntheticFocusEvents.compatibilityEnabled,
                NativeApplicationContextUnit.canPrepareObjectWrite(plan.operation) {
                // Preserve application activity when the last modal took its
                // key window away. This optional preparation never decides
                // admission of the already addressed business click.
                do {
                    let outcome = try await NativeFocusPipeline.prepareKeyboardTitle(
                        target, window: pointer.window, element: window, previousKeyWindow: .noKeyWindow,
                        contentPoint: preparation.point, check: boundary.checkConditions,
                        onPreparation: receipt.recordPreparation, onNonRepeatablePreparation: receipt.recordNonRepeatablePreparation,
                        onCleanupUnknown: receipt.recordCleanupUnknown, onNativePreparation: evidence.record)
                    if case .prepared = outcome { return true }
                } catch let failure as ClassifiedFailure
                    where NativeApplicationContextUnit.optionalPreparationUnavailable(failure) {
                    try boundary.checkConditions()
                }
            }
        }
        guard cold || tracking || handoff != nil,
            let hit = NativeInputWindowQuery.pointHit(at: preparation.point, application: pointer.window.pid).element
        else { return preparedKey }
        let process: NativeProcessIdentity
        let webActivity: NativeApplicationContextUnit.Requirement?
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
            webActivity = nil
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
            if hitRole == kAXTextFieldRole || hitRole == kAXTextAreaRole,
               NativeKeyboardTextEntry.read(hit)?.isPlainTextControl != true { return false }
            guard let provider = webClickReceiver(
                    captured: captured, cold: cold, needsWindow: preparation.needed, role: hitRole,
                    selected: { pressedSelectedText(hit, at: preparation.point) },
                    rootContent: { contentAtRoot(hit, at: preparation.point) },
                    sample: { includeSignedCopy in
                        NativeSelectedTextProviderQualification.sampleWebContentIdentity(
                            element: hit, presenterPID: pointer.window.pid, includeSignedCopy: includeSignedCopy)
                    }),
                let area = BackgroundEvents.hostedWebArea(hit, in: pointer.window, actual: provider.process.pid)
            else { return false }
            if case .element(let unit) = plan.target,
               pointer.pointerRequirement != .contentReceiver || unit.member != nil || !CFEqual(hit, unit.element) { return false }
            process = provider.process
            webActivity = provider.activity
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
                throw DriverError("the original click receiver changed during click preparation", code: .staleTarget)
            }
        }
        let prepared = webActivity != nil ? .unavailable : try await NativeFocusPipeline.prepareKeyboardTitle(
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
            guard webActivity != nil || localRow != nil, cold, !preparation.needed else { return false }
            let activity = try await NativeApplicationContextUnit(
                application: pointer.application, commandWindow: pointer.window.id).prepare(
                requirement: webActivity ?? .pointerActivity(pointer.window.id), check: check,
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
