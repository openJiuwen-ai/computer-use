// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY/RESOURCE: publish fixed-delivery click offers without preparing any
/// route. All facts remain bound to the existing operation and target.
@MainActor enum SampleNativeClickOffersPass {
    // A renderer button can own the passive caption at its center. Its
    // qualification already proves that relationship. A window address
    // alone does not distinguish a button press from text selection.
    static func backgroundButtonPress(
        _ receiver: NativeAddressedPointerReceiver.Qualification?, _ facts: NativeElementControl.ActionFacts
    ) -> Bool {
        guard !facts.foreground, facts.enabled == true, !facts.applicationMenuContext,
            facts.windowCloseCandidate == nil, facts.ordinaryClickAction == kAXPressAction else { return false }
        switch receiver {
        case .exactLocalElementPoint: return facts.role == kAXButtonRole || facts.role == kAXCheckBoxRole
        case .rendererButtonPoint: return facts.role == kAXButtonRole
        default: return false
        }
    }

    /// Only the read-only pointer probe can lose these facts while the original AX action remains usable.
    static func missingPointerObservation(_ error: Error) -> String? {
        if let error = error as? DriverError,
            [.inputUnavailable, .observationIncomplete, .unsupportedOperation].contains(error.code),
            error.effect != .possible && error.effect != .partial { return error.description }
        if error is NativePreparationUnavailable || error is NativeRouteUnavailable { return String(describing: error) }
        return nil
    }

    static func run(
        _ plan: NativeInputContextPlan, declarations: NativePrimitiveDeclarations, access: NativeQueryAccess
    ) async throws -> NativeSampledInput {
        let op = plan.operation, binding = plan.query.binding
        guard op.clickContract != nil, op.intent == "click" else {
            throw DriverError("click offers require the negotiated click operation", code: .invalidRequest)
        }
        if op.request.windowCloseControl {
            try access.scopes.checkWindowCloseControl(
                original: op.target, target: binding.wire, recoverable: op.request.windowCloseControlRecovery)
        }
        var input: [String: Any] = [
            "keyboardSurface": NSNull(), "focusedNode": NSNull(), "focusAncestors": [], "editor": NSNull(),
            "editorOwner": NSNull(), "selectionKnown": "unknown", "geometryCurrent": "unknown",
            "windowRoute": "unknown", "pointerRoute": "unknown"
        ]
        if let popup = op.presentedPopupPress {
            declarations.declareClick(.action(kAXPressAction, nil), offer: .presentedPopupPress)
            return NativeSampledInput(
                plan: plan, declarations: declarations, enabled: true,
                foreground: BackgroundTarget(popup.application).isForeground, input: input,
                nativeRole: kAXMenuItemRole, actionsComplete: true, applicationMenu: false)
        }
        var enabled: Bool?, foreground = false, role: String?, complete = false, menu = false
        var gridCell: NativeVCLGridCell?
        var modeledRowHasPointer = false
        var ordinaryButton = false
        @discardableResult func pointerOffers(
            _ pointer: NativePointerUnit, at point: CGPoint, exposure: Bool = false,
            addressedReceiver: NativeAddressedPointerReceiver.Qualification? = nil,
            foregroundHitRequired: Bool = false, captured: Bool = false,
            requiresExactElementHit: Bool = false, requiresPassiveCellMember: Bool = false,
            qtComboChoice: NativeQtComboChoice? = nil, comboList: NativeComboListChoice? = nil,
            prefersListPointer: Bool = false,
            interiorCandidate: NativeElementHitSelection.Candidate? = nil, exposedButtonCandidate: NativeElementHitSelection.Candidate? = nil,
            textGroupPoint: NativeTextGroupPoint? = nil, backgroundButtonPress: Bool = false,
            dialogButton: Bool = false
        ) throws -> Bool {
            try pointer.validateWindowIdentity()
            if let gridCell, gridCell.windowID != pointer.window.id || !NativeVCLGridCell.mouseIsAt(CGEvent(source: nil)?.location, point: point) {
                declarations.declareClick(.pointer(.click), offer: .init(
                    routeFamily: "macos.windowDirected.v1", delivery: .windowDirected, admission: .unavailable,
                    reason: gridCell.windowID == pointer.window.id ? gridCell.pointerRefusal
                        : "The spreadsheet grid under the point belongs to another window.", preparationOptions: []))
                input["pointerRoute"] = "no"
                return false
            }
            foreground = pointer.foregroundWindow(at: point)
            input["geometryCurrent"] = "yes"
            var transport = true
            do {
                try BackgroundEvents.requirePointerRoute(window: pointer.window)
            } catch is NativePreparationUnavailable { transport = false }
            let receiver = try addressedReceiver ?? pointer.addressedPointerReceiver(at: point)
            // A captured pixel already identifies a window-local destination. Element input
            // keeps its own hit and exposure obligations independently of event addressing.
            let declared = receiver.requirement(captured: captured)
            let requirement = declared ?? (captured ? .addressedWindow : .contentReceiver)
            let foregroundGeometry = receiver.requiresForegroundGeometry || (!captured && declared == nil)
            let directedPointer = pointer.requiring(foregroundGeometry ? .foregroundWindowPoint : requirement)
            let backgroundAvailable = transport && (declared != nil || captured) && !foregroundHitRequired
                && !foregroundGeometry && directedPointer.backgroundPreparationAvailable()
            let ready = transport && !exposure && !foregroundHitRequired
                && (!foregroundGeometry || foreground)
                && directedPointer.ready(at: point, delivery: .windowDirected)
            let canPrepare = backgroundAvailable && (!ready || requirement != .addressedWindow)
            let preparationOptions = canPrepare ? ["background"] : []
            var offer = NativeClickContract(
                routeFamily: "macos.windowDirected.v1", delivery: .windowDirected,
                admission: ready ? .ready : canPrepare ? .preparationRequired : .unavailable,
                reason: ready ? nil : !transport ? "Window-directed mouse transport is unavailable."
                    : canPrepare ? "The original window or element needs preparation for directed mouse input."
                    : "The current receiver has no background preparation for this point.",
                preparationOptions: preparationOptions,
                pointerRequirement: requirement, requiresForegroundGeometry: foregroundGeometry,
                requiresExactElementHit: requiresExactElementHit)
            offer.requiresPassiveCellMember = requiresPassiveCellMember
            offer.textGroupPoint = textGroupPoint
            offer.readsSystemCursor = gridCell != nil
            offer.interiorCandidate = interiorCandidate
            offer.exposedButtonCandidate = exposedButtonCandidate
            offer.backgroundButtonPress = backgroundButtonPress
            offer.qtComboChoice = qtComboChoice
            offer.comboList = comboList
            if transport, (ready || !preparationOptions.isEmpty), qtComboChoice?.prefersChoicePointer == true {
                modeledRowHasPointer = true
            }
            offer.prefersReadyWindowDirected = !dialogButton && receiver.prefersReadyDirectedClick(ordinaryButton: ordinaryButton)
                || modeledRowHasPointer || prefersListPointer
            if !captured, role == kAXCellRole, op.request.isPlainAddressedClick, plan.actuator?.relation == "controlPart",
                !offer.permitsElementPointer(hasActuator: true)
            {
                throw DriverError("the cell member cannot satisfy the original target's pointer contract", code: .inputUnavailable)
            }
            declarations.declareClick(.pointer(.click), offer: offer)
            input["pointerRoute"] = ready ? "yes" : "no"
            return ready
        }
        if binding.wire["capture"] is String {
            let captured = try binding.unit.resolveCapture(access.captures.input)
            let pointer = NativePointerUnit(capture: captured)
            let request = try NativePointerIntent(
                unit: "pointer_sequence", kind: "click", parameters: op.request.parameters, foreground: false)
            try pointer.validateParameters(request)
            let point = try pointer.point(request.start!)
            if let press = try NativeCoordinateMenuPress.match(
                intent: op.request, captured: captured, point: point, attempt: op.coordinateMenuPressAttempt)
            {
                declarations.declareClick(.action(kAXPressAction, nil), offer: press.offer)
                return NativeSampledInput(
                    plan: plan, declarations: declarations, enabled: nil, foreground: false,
                    input: input, nativeRole: nil, actionsComplete: false, applicationMenu: false)
            }
            var choice: NativeQtComboChoice?
            var gridCover: CGWindowID?
            let receiver = try pointer.addressedPointerReceiver(at: point) { hit, role, owner in
                choice = try NativeQtComboChoice.captured(captured, pixels: request.start!, hit: hit, role: role)
                if choice != nil { return .declaredInteraction }
                if let window = pointer.nativeWindow, let owner = owner(), !CFEqual(owner, window),
                    let process = NativeProcessIdentity.read(pointer.window.pid),
                    NativeMappedInputProvider.aquaVCL.isLoaded(in: process) {
                    gridCover = NativeCoveredWindowClick.sibling(owner, over: window, at: point, mapping: pointer.window)
                }
                if gridCover == nil { gridCell = NativeVCLGridCell.sample(hit, role: role, in: pointer.application) }
                return nil
            }
            if let gridCover {
                declarations.declareClick(.pointer(.click), offer: NativeCoveredWindowClick.offer(gridCover, captured: true))
                return NativeSampledInput(plan: plan, declarations: declarations, enabled: nil, foreground: false,
                                          input: input, nativeRole: nil, actionsComplete: false, applicationMenu: false)
            }
            if var cell = gridCell, cell.windowID == pointer.window.id, op.clickContract == "v3", NativeCoordinateMenuPress.permits(op.request), cell.canSelect {
                cell.pixels = request.start
                declarations.declareClick(.selection(.aquaCell(cell)), offer: .init(
                    routeFamily: NativeVCLGridCell.family, delivery: .objectSelection, admission: .ready,
                    reason: nil, preparationOptions: []))
            }
            try pointerOffers(pointer, at: point, addressedReceiver: receiver, captured: true, qtComboChoice: choice)
        } else if let node = binding.node {
            let facts = try access.objects.nativeActionFacts(node).resolvingDocument {
                try access.scopes.fixedInputWindow(binding.unit)
            }
            ordinaryButton = facts.isOrdinaryButton(for: op.request)
            enabled = facts.enabled
            foreground = facts.foreground
            role = facts.role.flatMap { $0.isEmpty ? nil : $0 }
            complete = facts.actions != nil
            menu = facts.applicationMenuContext
            let applicationRoot = access.directory.applicationRoot(binding.wire["surface"] as? String ?? "")?.kind
            var popupChoice = false
            if applicationRoot == nil, !menu, plan.actuator == nil, plan.receiver == nil, facts.qtComboChoice == nil,
                NativePopupClickPolicy.permitsIntent(op.request), let context = facts.popupContext
            {
                popupChoice = NativePopupClickPolicy.requiresPointer(
                    context: context, window: context.popup, currentWindowID: facts.popupElementWindowID, role: role,
                    enabled: facts.enabled, focusWritable: facts.focusWritable, actions: facts.actions,
                    same: { CFEqual($0, $1) })
            }
            let backgroundToggle = plan.receiver == nil && NativeToggleClickPolicy.prefersBackgroundPress(
                facts, plainClick: op.request.isPlainAddressedClick)
            let actionOffers: @MainActor (Bool) throws -> Void = { preferOpaqueRowPointer in
                guard plan.actuator == nil else { return }
                let isMenu = applicationRoot == .menuBar
                if isMenu, role == nil || role == kAXMenuItemRole,
                    NativePopupClickPolicy.permitsIntent(op.request), plan.receiver == nil
                {
                    let unit = try access.units.menuUnit(binding.wire, within: plan.within)
                    if NativeMenuCommandPolicy.requiresPointer(application: unit.application, element: unit.element, role: role) {
                        let offer = NativeMenuCommandPolicy.offer(
                            presented: unit.presentedLeafMenu(), available: BackgroundEvents.capabilities.windowDirectedTransport)
                        declarations.declareClick(.pointer(.click), offer: offer)
                        return
                    }
                }
                for action in facts.actions ?? [] where action.permitsInferredClick {
                    let displayField = facts.permitsDisplayFieldClick(action.name)
                    let windowClose = action.name == kAXPressAction && facts.windowCloseOwner != nil
                    let family: String
                    if windowClose { family = "macos.axAction.windowCloseButton" }
                    else if displayField { family = NativeDisplayField.clickFamily }
                    else { family = (isMenu ? "macos.menuAction." : "macos.axAction.") + action.name }
                    let readiness =
                        try isMenu
                        ? access.units.menuUnit(binding.wire, within: plan.within).readiness(enabled: enabled)
                        : NativeReadiness()
                    let actionUnit = NativeInputUnit.action(action.name, action.description)
                    let document = try isMenu || windowClose ? nil
                        : declarations.actionDocument(for: actionUnit, facts: facts)
                    let documentRequired: Bool
                    if let document, document.selectionRequired {
                        documentRequired = try document.observe() != .target
                    } else {
                        documentRequired = false
                    }
                    // Menu validation and ordinary controls can depend on the
                    // selected document. Admit only that independent preparation;
                    // the addressed action still checks fresh enabled at dispatch.
                    let actionEnabled = facts.permitsAction(action.name)
                    let supported = (isMenu || documentRequired || actionEnabled) && (!menu || isMenu)
                    let clippedRow = !isMenu && action.name == kAXPressAction ? facts.clippedTextPress : nil
                    let needsPreparation = (isMenu && !readiness.ready) || documentRequired || clippedRow != nil
                    var preparationOptions = [String]()
                    if isMenu || documentRequired { preparationOptions = ["background"] }
                    else if clippedRow != nil { preparationOptions = ["background"] }
                    var ordinaryOffer = NativeClickContract(
                        routeFamily: family, delivery: .objectAction,
                        admission: !supported ? .unavailable : needsPreparation ? .preparationRequired : .ready,
                        reason: supported
                            ? nil : "The selected native action is disabled or unavailable in this scope.",
                        preparationOptions: preparationOptions)
                    if windowClose { ordinaryOffer.actionRequirement = .windowCloseButton }
                    else if displayField { ordinaryOffer.actionRequirement = .displayField }
                    else if let clippedRow { ordinaryOffer.actionRequirement = .exposedTextRow(clippedRow) }
                    let offer = NativeOpaqueRowClick.actionOffer(ordinaryOffer, preferPointer: preferOpaqueRowPointer)
                    declarations.declareClick(
                        isMenu
                            ? .menuAction(action.name, action.description) : .action(action.name, action.description),
                        offer: NativePopupClickPolicy.actionOffer(
                            NativeToggleClickPolicy.actionOffer(
                                offer, action: action.name, role: role, tabGroup: facts.tabGroup,
                                supportsFallback: op.actionIntentOffers,
                                backgroundToggle: backgroundToggle),
                            requiresPointer: popupChoice || modeledRowHasPointer && action.name == kAXPressAction),
                        actionDocument: document, ordinaryElementClick: facts.ordinaryClickAction == action.name)
                }
            }
            let continuesReveal = op.requiresRevealedLeafHit(binding.wire, within: plan.within)
            var preferOpaqueRowPointer = false
            if applicationRoot == nil && !menu {
                // Independent semantic candidates use the addressed control's
                // own selection. Popup choices additionally bind their owner.
                let permitsPopupSelection = role == kAXMenuItemRole && plan.receiver == nil
                    && NativePopupClickPolicy.permitsIntent(op.request)
                let permitsTabSelection = role == kAXRadioButtonRole && facts.enabled == true
                    && plan.receiver == nil && NativeTabSelection.permits(op.request)
                if !continuesReveal, (op.clickContract == "v2" || op.clickContract == "v3"), plan.actuator == nil,
                    role == kAXRowRole || permitsPopupSelection || permitsTabSelection
                        || role == kAXTextFieldRole && plan.receiver == nil && NativeTabSelection.permits(op.request),
                    let selection = try access.objects.nativeSelectionContract(node, originalWindow: {
                            try access.scopes.fixedInputWindow(binding.unit)
                    })
                {
                    declarations.declareClick(
                        .selection(selection),
                        offer: NativeClickContract(
                            routeFamily: selection.family, delivery: .objectSelection, admission: .ready, reason: nil,
                            preparationOptions: []))
                    if case .aquaCell(let cell) = selection { gridCell = cell }
                }
                let sampleElementPointer: @MainActor () async throws -> Bool = {
                    var unit = try access.units.elementPointerUnit(binding.unit, actuator: plan.actuator)
                    unit.singleLeftClick = op.request.isPlainAddressedClick
                    unit.requiresPassiveCellMember = unit.singleLeftClick && role == kAXCellRole
                        && plan.actuator?.relation == "controlPart" && facts.popupContext == nil
                    // Explicit pointer gestures do not offer semantic selection.
                    // Still qualify the actual original grid cell before down.
                    if gridCell == nil, plan.actuator != nil || role == kAXTextFieldRole {
                        let pointedRole = plan.actuator == nil ? role : AXAccess.read(unit.element, kAXRoleAttribute).value as? String
                        gridCell = NativeVCLGridCell.sample(unit.element, role: pointedRole, in: unit.application)
                    }
                    if continuesReveal {
                        guard plan.actuator == nil, plan.receiver == nil, unit.qtComboChoice == nil,
                            facts.popupContext == nil
                        else {
                            throw DriverError("the revealed original element's route changed", code: .inputUnavailable)
                        }
                        let revealed = unit.requiringRevealedControlHit(role: role)
                        let (geometry, hit) = try revealed.geometryWithHit()
                        let pointer = revealed.pointerUnit(mapping: geometry.mapping)
                        try BackgroundEvents.requirePointerRoute(window: geometry.mapping)
                        foreground = pointer.foregroundWindow(at: geometry.point)
                        let ready = pointer.ready(at: geometry.point, delivery: .windowDirected)
                        input["geometryCurrent"] = "yes"
                        // The reveal's native proof retains an owned label in the original control scope.
                        // It is not an exact hit on the leaf or a separate actuator for the host to resolve.
                        if hit.map({ CFEqual($0, revealed.element) }) == true { input["pointerHit"] = node }
                        input["pointerRoute"] = ready ? "yes" : "no"
                        declarations.declareClick(.pointer(.click), offer: NativeClickClippedLeaf.continuationOffer(ready: ready))
                        return false
                    }
                    if plan.actuator == nil, plan.receiver == nil, role == kAXTextFieldRole, facts.popupContext == nil {
                        unit.comboList = NativeComboListChoice.query(unit, ancestors: facts.choiceAncestors)
                    }
                    let viewport = try unit.viewport()
                    if role == kAXMenuItemRole, unit.singleLeftClick, plan.receiver == nil, plan.actuator == nil,
                        !popupChoice, facts.qtComboChoice == nil, facts.permitsAction(kAXPressAction),
                        facts.ordinaryClickAction == kAXPressAction, let menu = facts.buttonMenu?(),
                        menu.pid == viewport.mapping.pid, menu.id != viewport.mapping.id
                    {
                        throw DriverError("the menu is tracking input outside the document window", code: .inputUnavailable)
                    }
                    if let exposure = viewport.exposure {
                        if popupChoice {
                            throw DriverError(
                                "the original popup choice must already be visible", code: .inputUnavailable)
                        }
                        if facts.popupContext == nil, plan.actuator == nil, plan.receiver == nil,
                            !op.didRevealClippedClickLeaf, !op.request.windowCloseControl,
                            NativePopupClickPolicy.permitsIntent(op.request),
                            let proof = try NativeClickClippedLeaf.outsideViewport(unit, exposure: exposure) {
                            try BackgroundEvents.requirePointerRoute(window: exposure.mapping)
                            declarations.declareClick(.pointer(.click), offer: proof.offer)
                            input["pointerRoute"] = "no"
                            return false
                        }
                        let receiver: NativeAddressedPointerReceiver.Qualification?
                        if plan.actuator == nil, unit.member == nil {
                            if unit.comboList != nil {
                                receiver = .originalElementNeedsExposure
                            } else {
                                receiver = unit.qtComboChoice != nil ? .declaredInteraction
                                    : NativeAddressedPointerReceiver.query(
                                        unit.element, role: role, actions: facts.actions?.map { $0.name },
                                        focusWritable: facts.focusWritable).exposureQualification
                            }
                        } else { receiver = nil }
                        // The viewport center receives preparation wheels; it
                        // need not advertise the original target's click. The
                        // selected element unit rechecks that target after the
                        // scroll, including an exact hit for undeclared content.
                        try pointerOffers(
                            unit.pointerUnit(mapping: exposure.mapping), at: exposure.point, exposure: true,
                            addressedReceiver: receiver, qtComboChoice: unit.qtComboChoice, comboList: unit.comboList)
                        return false
                    }
                    let checkCoveredButton = plan.actuator == nil && plan.receiver == nil && unit.member == nil
                        && unit.logicalWindow == nil && unit.qtComboChoice == nil && facts.popupContext == nil
                        && facts.windowCloseCandidate == nil && !op.request.windowCloseControl
                        && role == kAXButtonRole && facts.enabled == true
                        && NativePopupClickPolicy.permitsIntent(op.request)
                        && NativeAction.matches(facts.actions, name: kAXPressAction, description: nil)
                    var sampled = try unit.observedGeometry(in: viewport, confirmCoveredActivation: checkCoveredButton)
                    if plan.actuator == nil, plan.receiver == nil, facts.popupContext == nil {
                        let check: @MainActor () throws -> Void = {
                            try RequestDiagnostics.checkCancellation()
                            try op.check()
                        }
                        sampled = try await unit.refreshRejectedClick(sampled, guardOperation: check)
                        // Defer image capture while an independent press remains
                        // eligible. A rejected, unsent press can fall back to a
                        // newly discovered point on that same button.
                        if !NativePopupClickPolicy.permitsIntent(op.request)
                            || op.undispatchedButtonPress == node
                            || facts.actions?.contains(where: { $0.name == kAXPressAction }) != true {
                            sampled = try await unit.discoverClippedButtonPoint(sampled, sharing: access.sharing, check: check)
                        }
                    }
                    if plan.actuator?.relation == "controlPart", sampled.basis != .exactHit {
                        throw DriverError("the current point does not hit the selected control part", code: .inputUnavailable)
                    }
                    if unit.comboList != nil, sampled.basis != .exactHit, sampled.basis != .localChildRegion {
                        throw DriverError("the presented combo row has no confirmed point", code: .inputUnavailable)
                    }
                    input["geometryCurrent"] = "yes"
                    if plan.actuator == nil, plan.receiver == nil, facts.popupContext == nil,
                        !op.request.windowCloseControl, let cover = NativeCoveredWindowClick.sibling(unit, viewport, sampled)
                    {
                        declarations.declareClick(.pointer(.click), offer: NativeCoveredWindowClick.offer(cover))
                        input["pointerRoute"] = "no"
                        return false
                    }
                    if let hit = sampled.hit {
                        if CFEqual(hit, unit.element) {
                            input["pointerHit"] = binding.node!
                        } else if let member = unit.member, CFEqual(hit, member) {
                            input["pointerHit"] = plan.actuator!.node
                        } else {
                            do {
                                input["pointerHit"] = try access.objects.registerNativeRoot(
                                    hit, app: unit.application, scope: string(binding.wire["surface"], label: "surface")
                                )
                            } catch let error as DriverError where error.code == .staleTarget {
                                input.removeValue(forKey: "pointerHit")
                            }
                        }
                    }
                    if !popupChoice, facts.popupContext == nil, plan.actuator == nil, plan.receiver == nil,
                        !op.didRevealClippedClickLeaf, NativePopupClickPolicy.permitsIntent(op.request),
                        let proof = try NativeClickClippedLeaf.sample(unit, hit: sampled)
                    {
                        declarations.declareClick(.pointer(.click), offer: proof.offer)
                        input["pointerRoute"] = "no"
                        return false
                    }
                    let hasPreparationRoute = sampled.preparation != .unavailable
                    guard sampled.dispatchGeometryReady || !popupChoice && hasPreparationRoute else {
                        if plan.actuator == nil, plan.receiver == nil,
                            facts.popupContext == nil, role == kAXGroupRole, NativePopupClickPolicy.permitsIntent(op.request),
                            facts.actions?.allSatisfy({ $0.name == kAXShowMenuAction || $0.name == "AXScrollToVisible" }) == true,
                            op.request.parameters.keys.allSatisfy({ $0 == "button" || $0 == "count" }),
                            let proof = try NativeTextGroupPoint.discover(unit, viewport)
                        {
                            let pointer = unit.pointerUnit(mapping: viewport.mapping)
                            try pointerOffers(pointer, at: proof.point, addressedReceiver: .originalElementPoint,
                                              textGroupPoint: proof)
                            return false
                        }
                        throw DriverError(
                            "the current hit does not confirm the original element and has no window preparation route",
                            code: .inputUnavailable)
                    }
                    let geometry = sampled.geometry
                    let pointer = unit.pointerUnit(mapping: geometry.mapping)
                    if popupChoice, let context = facts.popupContext {
                        // Use the existing readiness sample and its physical hit.
                        try pointer.validateWindowIdentity()
                        let physical = pointer.physicalClickSample(at: geometry.point)
                        try RequestDiagnostics.checkCancellation()
                        var proof: NativePopupPointerQualification?
                        if physical.ready, let hit = physical.hit {
                            let correctWindow = facts.popupElementWindowID == context.ownerWindowID
                            let popupItemEnabled = facts.enabled != false
                            if context.kind != .submenu || correctWindow && popupItemEnabled {
                                proof = NativePopupPointerQualification(
                                    context: context, element: unit.element, pid: unit.application.processIdentifier,
                                    sample: .init(
                                        geometry: geometry, hit: sampled.hit, physicalHit: hit,
                                        foreground: physical.foreground), same: { CFEqual($0, $1) })
                            }
                        }
                        foreground = physical.foreground
                        input["geometryCurrent"] = "yes"
                        input["pointerRoute"] = proof == nil ? "no" : "yes"
                        declarations.declareClick(.pointer(.click), offer: NativePopupClickPolicy.pointerOffer(proof))
                    } else {
                        let opaqueRowContent: Bool
                        let directListItem: Bool
                        if plan.actuator == nil, plan.receiver == nil, facts.popupContext == nil,
                            sampled.basis == .exactHit, let hit = sampled.hit, CFEqual(hit, unit.element),
                            NativePopupClickPolicy.permitsIntent(op.request)
                        {
                            opaqueRowContent = try NativeOpaqueRowClick.provesPointerReceiver(
                                unit, role: role, enabled: facts.enabled, focusWritable: facts.focusWritable,
                                actions: facts.actions)
                            directListItem = unit.qtComboChoice == nil && sampled.preparation == .geometryReady && facts.enabled == true
                                ? try NativeDirectListClick.prefersPointer(
                                    unit.element, role: role, actions: facts.actions?.map(\.name), pid: geometry.mapping.pid)
                                : false
                        } else {
                            opaqueRowContent = false
                            directListItem = false
                        }
                        let addressedReceiver: NativeAddressedPointerReceiver.Qualification?
                        let exactPopupChoice = unit.qtComboChoice != nil && sampled.basis == .exactHit
                            && sampled.hit.map { CFEqual($0, unit.element) } == true
                        if exactPopupChoice || directListItem {
                            // Exact membership and hit identify the addressed choice.
                            // A popup does not need a separate key window to receive this click.
                            addressedReceiver = .originalElementPoint
                        } else if unit.qtComboChoice != nil || opaqueRowContent || unit.requiresPassiveCellMember {
                            addressedReceiver = .declaredInteraction
                        } else if role == kAXStaticTextRole || role == kAXCheckBoxRole, let member = unit.member,
                            plan.actuator?.relation == "controlPart"
                        {
                            let exactMemberHit: Bool
                            if sampled.basis == .exactHit, let hit = sampled.hit {
                                exactMemberHit = CFEqual(hit, member)
                            } else {
                                exactMemberHit = false
                            }
                            addressedReceiver = NativeAddressedPointerReceiver.passiveCaptionContextQualification(
                                intent: op.request, ownerRole: role, ownerActions: facts.actions?.map(\.name),
                                memberRole: AXAccess.read(member, kAXRoleAttribute).value as? String,
                                exactMemberHit: exactMemberHit)
                        } else if plan.actuator == nil, unit.member == nil {
                            let exact = sampled.hit.map { CFEqual($0, unit.element) } == true
                            let local = op.request.isPlainAddressedClick && plan.receiver == nil && facts.popupContext == nil
                                && (sampled.basis == .exactHit && exact || sampled.recreatedOriginalHit)
                                && sampled.preparation == .geometryReady
                                && BackgroundEvents.accessibilityProcessID(unit.element) == geometry.mapping.pid
                            let receiver = !local && sampled.basis == .exactHit
                                ? NativeAddressedPointerReceiver.query(
                                    unit.element, role: role, actions: facts.actions?.map { $0.name },
                                    focusWritable: facts.focusWritable)
                                : NativeAddressedPointerReceiver(role: role, actions: facts.actions?.map { $0.name })
                            addressedReceiver = try receiver.retainedElementQualification(
                                basis: sampled.basis, preparation: sampled.preparation,
                                exactOriginalHit: exact,
                                popup: facts.popupContext != nil,
                                mouseButton: op.request.parameters["button"] as? String ?? "left",
                                coveredUIKitActivation: sampled.coveredUIKitActivation, singleLocalClick: local,
                                recreatedOriginalHit: sampled.recreatedOriginalHit) {
                                    guard plan.receiver == nil else { return false }
                                    let proof = try NativeSelectedTextProviderQualification.sampleChromiumWeb(element: unit.element)
                                    return proof?.actualPID == geometry.mapping.pid
                                }
                        } else { addressedReceiver = nil }
                        let button = backgroundButtonPress(addressedReceiver, facts)
                        let ready = try pointerOffers(
                            pointer, at: geometry.point, addressedReceiver: addressedReceiver,
                            foregroundHitRequired: sampled.preparation == .foreground,
                            requiresExactElementHit: exactPopupChoice || directListItem || opaqueRowContent || addressedReceiver == .exposedButtonPoint
                                || addressedReceiver == .exactLocalElementPoint,
                            requiresPassiveCellMember: unit.requiresPassiveCellMember,
                            qtComboChoice: unit.qtComboChoice, comboList: unit.comboList, prefersListPointer: directListItem,
                            interiorCandidate: geometry.candidate.isInterior ? geometry.candidate : nil,
                            exposedButtonCandidate: addressedReceiver == .exposedButtonPoint ? geometry.candidate : nil,
                            backgroundButtonPress: button,
                            dialogButton: button && role == kAXButtonRole && op.request.isPlainAddressedClick
                                && plan.receiver == nil && facts.popupContext == nil
                                && facts.dialogContext != nil)
                        return ready && opaqueRowContent
                    }
                    return false
                }
                do {
                    preferOpaqueRowPointer = try await sampleElementPointer()
                } catch {
                    guard let reason = missingPointerObservation(error) else { throw error }
                    try RequestDiagnostics.checkCancellation()
                    try op.check()
                    declarations.declareClick(
                        .pointer(.click),
                        offer: .init(
                            routeFamily: "macos.windowDirected.v1", delivery: .windowDirected,
                            admission: .insufficientEvidence, reason: reason, preparationOptions: []))
                }
            }
            if !continuesReveal { try actionOffers(preferOpaqueRowPointer) }
        } else {
            throw DriverError("click requires an element or captured target", code: .invalidRequest)
        }
        return NativeSampledInput(
            plan: plan, declarations: declarations, enabled: enabled, foreground: foreground, input: input,
            nativeRole: role, actionsComplete: complete, applicationMenu: menu)
    }
}
