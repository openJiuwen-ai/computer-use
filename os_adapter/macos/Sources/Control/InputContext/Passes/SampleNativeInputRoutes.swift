// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// QUERY/RESOURCE: sample existing route facts and register observed native parts
/// in the original registry; no preparation.
@MainActor enum SampleNativeInputRoutesPass {
    private static func textValueFacts(
        _ plan: NativeInputContextPlan, originalAddressedElement: Bool, requestedText: String, access: NativeQueryAccess
    ) async throws -> (NativeElementControl.TextValueFacts?, NativeUnitTarget) {
        let binding = plan.query.binding
        guard plan.operation.intent == "replace", plan.actuator == nil, let ref = binding.node else {
            return (nil, binding.unit)
        }
        func currentFacts(_ source: NativeUnitTarget) throws -> NativeElementControl.TextValueFacts {
            try access.objects.nativeTextValueFacts(
                ref, replacementText: originalAddressedElement ? requestedText : "",
                originalWindow: { try access.scopes.fixedInputWindow(source)?.window })
        }
        let initial = try currentFacts(binding.unit)
        let recovery = plan.operation.chromiumTextRecoveryProof(for: binding.wire)
        guard originalAddressedElement, initial.contract?.independent != true, !initial.foreground,
            let pending = initial.pendingProvider, recovery == nil || recovery == pending
        else { return (initial, binding.unit) }
        // The provider wait separates discovery from any subsequent receiver
        // query. Even an unsuccessful wait can outlive the initial window graph.
        let next = NativeUnitTarget.live(binding.wire)
        guard try await NativeProviderTextValueQuery.waitForGeometry(pending, activation: access.accessibilityActivation)
        else { return (initial, next) }
        // Reuse the original reference and prove the same addressed window and
        // provider node. A changed renderer never creates a new target here.
        let refreshed = try refreshTextValueFacts(matching: pending, check: {
            try RequestDiagnostics.checkCancellation()
            try plan.operation.check()
            }, observe: { try currentFacts(next) })
        return (refreshed, next)
    }

    static func refreshTextValueFacts(
        matching pending: NativeProviderTextValueEvidence.Proof, check: () throws -> Void,
        observe: () throws -> NativeElementControl.TextValueFacts
    ) throws -> NativeElementControl.TextValueFacts? {
        try check()
        let refreshed: NativeElementControl.TextValueFacts
        do {
            refreshed = try observe()
        } catch let error as DriverError where error.code == .observationIncomplete {
            try check()
            // This resample belongs only to the optional setter. Leave it
            // unoffered and let the keyboard branch check its own receiver.
            diagnose("text-value provider observation incomplete after readiness wait")
            return nil
        }
        try check()
        guard case .providerAtomicFullReplacement(let proof) = refreshed.contract?.semantics, proof != pending
        else { return refreshed }
        return NativeElementControl.TextValueFacts(
            contract: nil, enabled: refreshed.enabled, foreground: refreshed.foreground,
            geckoProvider: refreshed.geckoProvider, pendingProvider: nil)
    }

    static func selectableTextValueContract(
        _ facts: NativeElementControl.TextValueFacts?, target: [String: Any], operation: NativeOperation
    ) -> NativeElementControl.TextValueContract? {
        guard let facts, let contract = facts.contract else { return nil }
        let recovery = operation.chromiumTextRecoveryProof(for: target)
        switch contract.semantics {
        case .providerAtomicFullReplacement(let proof):
            if let recovery, recovery != proof { return nil }
        case .geckoAtomicFullReplacement(let proof):
            if proof != operation.geckoTextProvider { return nil }
        case .propertyReplacement(let independent):
            if !independent, let recovery, let pending = facts.pendingProvider, recovery != pending { return nil }
        }
        return contract
    }

    enum ValueEditFocus { case current, prepare }

    // A covered renderer can retain the selection from the last AX read
    // even after the DOM caret moves. Ask it to publish before sampling the
    // receiver. The hit is never a new binding or evidence of focus.
    static func originalValueFocus(
        _ element: AXUIElement, foreground: Bool, text: String, refresh: () -> Void,
        sample: () throws -> NativeReceiverSnapshot, canPrepare: () -> Bool
    ) rethrows -> (state: NativeReceiverSnapshot, phase: ValueEditFocus)? {
        if !foreground, !text.isEmpty { refresh() }
        let state = try sample()
        if state.receiver(element) == "yes" { return (state, .current) }
        guard !foreground, !state.foreground, !text.isEmpty, canPrepare() else { return nil }
        return (state, .prepare)
    }

    static func contextualRange(
        _ selection: NativeReplacementUnit.Selection, readiness: NativeReadiness,
        phase: ValueEditFocus = .current, originalField: () -> NativeKeyboardTextEntry?
    ) -> Bool {
        let pending = readiness.pending == ["receiver"]
            || phase == .prepare && readiness.pending == ["receiver", "selection"]
        guard selection == .range || selection == .selectedArea,
            phase == .current && readiness.ready || pending && readiness.preparationAllowed,
            let field = originalField() else { return false }
        guard field.isPlainTextControl, field.subrole == nil else { return false }
        return selection == .range || field.role == kAXTextAreaRole
    }

    static func valueRange(
        _ contract: NativeReplacementUnit.Selection, phase: ValueEditFocus, area: NativeKeyboardTextEntry?,
        writable: () -> Bool, read: (NativeKeyboardTextEntry) -> NativeTextSelection?
    ) -> NativeReplacementUnit.Selection {
        // A blurred area can still expose its old selection, or none. Only
        // a writable range can be offered before the live receiver is known.
        if phase == .prepare {
            guard contract == .selectAll, area?.role == kAXTextAreaRole, area?.subrole == nil,
                writable() else { return contract }
            return .selectedArea
        }
        return contract.usingSelectedArea(area, writable: writable, read: read)
    }

    // Keep the independent value setter available. A focused numeric field
    // can establish a full selection inside its own editing recipe.
    private static func declareEditForValue(
        _ plan: NativeInputContextPlan, unitTarget: NativeUnitTarget, text: String, foreground: Bool, enabled: Bool?,
        declarations: NativePrimitiveDeclarations, access: NativeQueryAccess
    ) throws -> ValueEditFocus? {
        let binding = plan.query.binding.wire
        guard let source = access.scopes.retainedForegroundSource(binding), let element = source.element
        else { return nil }
        let pid = source.application.processIdentifier
        do {
            var unit = try access.units.keyboardUnit(unitTarget, actuator: plan.actuator, receiver: plan.receiver)
            guard unit.element.map({ CFEqual($0, element) }) == true else { return nil }
            unit.originalAddressedElement = true
            if foreground, !plan.operation.addressedRangeEditRefused {
                let edit = NativeSelectedTextUnit(application: unit.application, window: unit.window, element: element)
                if let range = try edit.chromiumRangeContract(), try edit.readiness(range).ready {
                    declarations.declare(.selectedText(range), supported: true, enabled: enabled) { _ in NativeReadiness() }
                    return .current
                }
            }
            guard let (state, phase) = try originalValueFocus(
                element, foreground: foreground, text: text, refresh: {
                    NativeChromiumWindowRead.refreshEditorSelection(element, pid: pid)
                }, sample: { try unit.sample() }, canPrepare: {
                    plan.operation.intentEvidence && AXAccess.writable(element, kAXFocusedAttribute).value == true
                }),
                let contract = NativeReplacementUnit(element: element).contract(),
                let proposal = try unit.textProposal(kind: .replace, text: text, state: state)
            else { return nil }
            let mayEditRange = !foreground && !text.isEmpty && proposal.permitsBackgroundRange
            guard phase == .current || mayEditRange else { return nil }
            let area = contract == .selectAll && mayEditRange ? NativeKeyboardTextEntry.read(element) : nil
            let selection = valueRange(contract, phase: phase, area: area, writable: {
                AXAccess.writable(element, kAXSelectedTextRangeAttribute).value == true
            }) { $0.selection(element) }
            let policy = declarations.keyboardPolicy(kind: .replace, selection: selection, observed: proposal.interpreter.kind)
            guard try unit.textTransportSupport(kind: .replace, text: text, state: state, textPolicy: policy).supported
            else { return nil }
            let sampled = try unit.readiness(
                kind: .replace, text: text, replacement: selection, state: state, textPolicy: policy)
            let contextual = contextualRange(selection, readiness: sampled, phase: phase) {
                if selection == .selectedArea { return area }
                guard mayEditRange,
                    let field = NativeKeyboardTextEntry.read(element),
                    phase == .prepare || field.selection(element) != nil
                else { return nil }
                return field
            }
            guard phase == .current && sampled.ready || contextual else { return nil }
            try declarations.declare(.keyboard(.replace, selection, policy), supported: true, enabled: enabled,
                                     contextualRange: contextual) { prepared in
                guard prepared, !sampled.ready else { return sampled }
                return try unit.readiness(
                    kind: .replace, text: text, replacement: selection, prepared: true, state: state, textPolicy: policy)
            }
            return phase
        } catch is NativeRouteUnavailable {
            try RequestDiagnostics.checkCancellation()
            return nil
        } catch let error as DriverError where [.staleTarget, .observationIncomplete, .inputUnavailable].contains(error.code) {
            try RequestDiagnostics.checkCancellation()
            return nil
        }
    }

    private static func currentWebKitMark(
        _ unit: NativeKeyboardUnit, state: NativeReceiverSnapshot
    ) throws -> NativeSelectedTextUnit.Contract? {
        // During composition WebKit can deliver keydown/keyup to this field
        // without producing an input event. A pending mark identifies the
        // insertion range. No mark means the regular keyboard remains in use.
        guard let editor = try NativeWebKitRangeInsertion.currentEditor(state, in: unit.window, discover: {
            try NativeHostedKeyboardFocus.windowFocusedText(in: unit.window) { document in
                guard let pid = BackgroundEvents.accessibilityProcessID(document),
                    pid != unit.application.processIdentifier else { return nil }
                return NativeWebKitRangeInsertion.selectedEditor(in: document)
            }
        }),
            let pid = BackgroundEvents.accessibilityProcessID(editor), pid != unit.application.processIdentifier,
            NativeWebKitRangeInsertion.activeMark(
                AXAccess.read(editor, NativeWebKitRangeInsertion.markedRange).value) != nil
        else { return nil }
        let selected = NativeSelectedTextUnit(application: unit.application, window: unit.window, element: editor)
        do { return try selected.webKitRangeContract(currentMark: true) }
        catch let error as DriverError
            where [.inputUnavailable, .observationIncomplete, .staleTarget].contains(error.code)
        {
            try RequestDiagnostics.checkCancellation()
            return nil
        }
    }

    private static func webKitRangeOffer(
        _ plan: NativeInputContextPlan, unitTarget: NativeUnitTarget, originalAddressedElement: Bool,
        text: String, access: NativeQueryAccess
    ) throws -> (contract: NativeSelectedTextUnit.Contract, foreground: Bool)? {
        let replace = plan.operation.intent == "replace"
        guard originalAddressedElement, replace || plan.operation.intent == "insert", !text.isEmpty,
            !plan.operation.addressedRangeEditRefused
        else { return nil }
        do {
            let unit = try access.units.selectedTextUnit(unitTarget, actuator: nil, receiver: nil)
            guard let contract = try unit.webKitRangeContract(replace: replace) else { return nil }
            return (contract, BackgroundTarget(unit.application).isForeground)
        } catch let error as DriverError where [.inputUnavailable, .observationIncomplete].contains(error.code) {
            // The optional route cannot establish its own window or provider.
            // Other mechanisms sample their own readiness below.
            try RequestDiagnostics.checkCancellation()
            return nil
        }
    }

    static func run(
        _ plan: NativeInputContextPlan, declarations: NativePrimitiveDeclarations, access: NativeQueryAccess
    ) async throws -> NativeSampledInput {
        let queryScope = plan.query, op = plan.operation
        let binding = queryScope.binding
        let actuator = plan.actuator, receiver = plan.receiver
        let originalAddressedElement = actuator == nil && receiver == nil && binding.node != nil
            && binding.node == op.target["node"] as? String && !(binding.wire["capture"] is String)
        let requestedText = op.request.parameters["text"] as? String ?? ""
        func declare(
            _ unit: NativeInputUnit, supported: Bool,
            readiness: (Bool) throws -> NativeReadiness = { _ in NativeReadiness() }
        ) rethrows { try declarations.declare(unit, supported: supported, enabled: enabled, readiness: readiness) }
        let enabled: Bool?, foreground: Bool
        var input: [String: Any] = [
            "keyboardSurface": NSNull(), "focusedNode": NSNull(), "focusAncestors": [], "editor": NSNull(),
            "editorOwner": NSNull(), "selectionKnown": "unknown", "geometryCurrent": "unknown",
            "windowRoute": "unknown", "pointerRoute": "unknown"
        ]
        let originalNode = binding.node
        let recordPointer: @MainActor (NativeElementPointerUnit, String?) throws -> NativeReadiness = { unit, geometryNode in
            let pointer = try unit.conditions()
            input["geometryCurrent"] = pointer.geometry ? "yes" : "unknown"
            input["pointerRoute"] = pointer.geometry ? (pointer.route ? "yes" : "no") : "unknown"
            if let hit = pointer.hit {
                let reference: String
                if CFEqual(hit, unit.element) {
                    reference = geometryNode ?? originalNode!
                } else if let member = unit.member, CFEqual(hit, member) {
                    reference = actuator!.node
                } else {
                    do {
                        reference = try access.objects.registerNativeRoot(
                            hit, app: unit.application, scope: string(binding.wire["surface"], label: "surface"))
                    } catch let error as DriverError where error.code == .staleTarget {
                        // This optional hit disappeared while reading. It
                        // cannot invalidate a usable action on the owner.
                        input.removeValue(forKey: "pointerHit")
                        return pointer.readiness
                    }
                }
                input["pointerHit"] = reference
                if let point = pointer.recoveredWheelPoint, let anchor = actuator?.anchor, let host = actuator?.region {
                    op.wheelPointHandoff = .init(binding: binding.wire, anchor: anchor, host: host,
                                                member: reference, window: unit.window, hit: hit, geometry: point)
                }
            }
            return pointer.readiness
        }
        var nativeRole: String?, actionsComplete = false, applicationMenu = false
        var webTypingRefusal: String?
        // An independent object edit does not need a keyboard receiver.
        // Do not sample or prepare unrelated focus to declare it.
        // Optional keyboard receiver evidence must not erase a setter
        // addressed to this same object. A selected internal editor is
        // different: its owner must not receive the child's replacement.
        let (textFacts, unitTarget) = try await textValueFacts(
            plan, originalAddressedElement: originalAddressedElement, requestedText: requestedText, access: access)
        if let proof = textFacts?.geckoProvider { op.retainGeckoTextProvider(proof) }
        let valueContract = selectableTextValueContract(textFacts, target: binding.wire, operation: op)
        if op.intent == "selectText" {
            guard originalAddressedElement, plan.within.isEmpty else {
                throw DriverError("selectText requires the original element", code: .invalidRequest)
            }
            let unit = try access.units.selectedTextUnit(unitTarget, actuator: nil, receiver: nil)
            enabled = AXAccess.enabled(unit.element)
            foreground = BackgroundTarget(unit.application).isForeground
            nativeRole = AXAccess.read(unit.element, kAXRoleAttribute).value as? String
            let writable = AXAccess.writable(unit.element, kAXSelectedTextRangeAttribute).value
            try declare(.literalSelection, supported: writable != false)
        } else if queryScope.optionalFocusRowUnavailable {
            let original = access.scopes.retainedForegroundSource(binding.wire)
            enabled = original?.element.flatMap(AXAccess.enabled)
            foreground = original.map { BackgroundTarget($0.application).isForeground } ?? false
            nativeRole = original?.element.flatMap { AXAccess.read($0, kAXRoleAttribute).value as? String }
            declare(.keyboard(.key), supported: false) { _ in NativeReadiness([("receiver", "no")]) }
        } else if let actuator, actuator.relation == "scrollPage" {
            let facts = try access.objects.nativeActionFacts(binding.node!)
            enabled = facts.enabled
            foreground = facts.foreground
            nativeRole = facts.role
            try declare(.scroll, supported: !plan.query.pageRouteUnavailable)
        } else if let actuator, actuator.relation == "scrollPointer" {
            _ = try NativePointerIntent(
                unit: "pointer_sequence", kind: op.intent, parameters: op.request.parameters, foreground: false,
                element: true)
            let facts = try access.objects.nativeActionFacts(binding.node!)
            enabled = facts.enabled
            foreground = facts.foreground
            nativeRole = facts.role
            let unit = try access.units.elementPointerUnit(unitTarget, actuator: actuator)
            let retained = try op.wheelPointHandoff?.apply(to: unit, binding: binding.wire, actuator: actuator) ?? unit
            let readiness = try recordPointer(retained, actuator.anchor ?? actuator.region)
            declare(.pointer(.scroll), supported: true, readiness: { _ in readiness })
        } else if let actuator, actuator.relation == "controlPart" {
            let facts = try access.objects.nativeActionFacts(binding.node!)
            enabled = facts.enabled
            foreground = facts.foreground
            nativeRole = facts.role
            let readiness = try recordPointer(access.units.elementPointerUnit(unitTarget, actuator: actuator), nil)
            declare(.pointer(.click), supported: true, readiness: { _ in readiness })
        } else if op.intent == "drag", op.request.parameters["from"] != nil || op.request.parameters["to"] != nil {
            let pointer = try NativePointerIntent(
                unit: "pointer_sequence", kind: op.intent, parameters: op.request.parameters, foreground: false)
            guard let drag = pointer.addressedDrag else {
                throw DriverError("element drag endpoint contract is missing", code: .invalidRequest)
            }
            try NativeAddressedDrag.validateBinding(drag, primary: binding.wire)
            enabled = nil
            foreground = access.scopes.retainedForegroundSource(binding.wire).map {
                BackgroundTarget($0.application).isForeground
            } ?? false
            let supported = BackgroundEvents.capabilities.windowDirectedTransport
            input["pointerRoute"] = supported ? "yes" : "no"
            try declare(.pointer(.drag), supported: supported)
        } else if binding.wire["capture"] is String, op.intent == "key" {
            let request = try NativeWindowPointKey(op.request.parameters)
            let captured = try unitTarget.resolveCapture(access.captures.input)
            _ = try NativeCapturedPointerPlan(mapping: captured.mapping).point(request.pixel)
            enabled = nil
            foreground = BackgroundTarget(captured.entry.surface.owner).isForeground
            input["geometryCurrent"] = "yes"
            let supported = BackgroundEvents.capabilities.windowDirectedTransport
                && (try? BackgroundEvents.requireKeyboardRoute()) != nil
            try declare(.windowPointKey, supported: supported)
        } else if binding.wire["capture"] is String, let kind = NativePointerIntent.Kind(rawValue: op.intent) {
            let unit = NativePointerUnit(capture: try unitTarget.resolveCapture(access.captures.input))
            let request = try NativePointerIntent(
                unit: "pointer_sequence", kind: op.intent, parameters: op.request.parameters, foreground: false)
            let point = try unit.point(request.start!)
            enabled = nil
            foreground = unit.foregroundWindow(at: point)
            input["geometryCurrent"] = "yes"
            let ready = unit.ready(at: point, kind: kind)
            input["pointerRoute"] = ready ? "yes" : "no"
            let pending = [("receiver", ready ? "yes" : "no")]
            // A physical foreground switch cannot create a missing window-addressed transport.
            declare(.pointer(kind), supported: BackgroundEvents.capabilities.windowDirectedTransport,
                    readiness: { _ in NativeReadiness(pending) })
        } else if let facts = textFacts, let contract = valueContract, contract.independent {
            enabled = facts.enabled
            foreground = facts.foreground
            try declare(.textValue(contract), supported: true)
            if originalAddressedElement, case .providerAtomicFullReplacement = contract.semantics,
                let phase = try declareEditForValue(
                    plan, unitTarget: unitTarget, text: requestedText, foreground: foreground, enabled: enabled,
                    declarations: declarations, access: access)
            {
                nativeRole = contract.role
                if phase == .current {
                    input["windowRoute"] = "yes"
                    input["keyboardSurface"] = binding.wire["surface"]
                    input["focusedNode"] = binding.node
                    input["selectionKnown"] = "yes"
                }
            }
        } else if let range = try webKitRangeOffer(
            plan, unitTarget: unitTarget, originalAddressedElement: originalAddressedElement,
            text: requestedText, access: access)
        {
            enabled = true
            foreground = range.foreground
            nativeRole = range.contract.role
            input["selectionKnown"] = "yes"
            try declare(.selectedText(range.contract), supported: true)
        } else if op.intent == "key", binding.node == nil, binding.wire["rootWindow"] is NSNull,
            binding.wire["capture"] is NSNull, plan.within.isEmpty, actuator == nil, receiver == nil,
            let unit = try access.units.applicationKeyboardUnit(binding.wire)
        {
            enabled = nil
            foreground = unit.isForeground()
            applicationMenu = true
            if foreground, let key = op.request.parameters["key"] as? String, let command = try unit.command(key) {
                try declare(.applicationCommand(command), supported: true)
            }
        } else if let kind = NativeKeyboardIntent.Kind(rawValue: op.intent) {
            var unit = try access.units.keyboardUnit(unitTarget, actuator: plan.actuator, receiver: plan.receiver)
            let documentCommand = unit.windowCommandScope && unit.element == nil && binding.node == nil
            if documentCommand || originalAddressedElement, plan.within.isEmpty, actuator == nil, receiver == nil,
                !(binding.wire["capture"] is String) {
                switch NativePresentedMenuKey.destination(
                    for: kind, key: op.request.parameters["key"] as? String,
                    in: NativePresentedMenu.current(pid: unit.application.processIdentifier,
                        addressedWindow: documentCommand && kind == .key ? unit.window : nil), window: unit.window,
                    element: unit.element, documentCommand: documentCommand) {
                case .popup(let menu):
                    declarations.declare(.presentedMenuKey(menu), supported: true, enabled: nil) { _ in NativeReadiness() }
                    input["windowRoute"] = "yes"
                    input["keyboardSurface"] = binding.wire["surface"]
                    return NativeSampledInput(
                        plan: plan, declarations: declarations, enabled: nil,
                        foreground: BackgroundTarget(unit.application).isForeground, input: input, nativeRole: nil,
                        actionsComplete: false, applicationMenu: false)
                case .conflictingTarget(let menu):
                    let first = op.conflictingKeyMenu == nil
                    op.conflictingKeyMenu = menu
                    // Dismissal can change focus. Sample the requested receiver afterwards.
                    if first { try await NativePresentedMenuKey.allowTrackingToEnd(menu, for: unit.window) }
                case .ordinary: break
                }
                if kind == .insert || kind == .replace, !op.addressedRangeEditRefused,
                    originalAddressedElement || binding.wire["rootWindow"] is String,
                    let document = try NativeDocumentTextEdit.sample(unit, replace: kind == .replace)
                {
                    declarations.declare(.documentText(document), supported: true, enabled: true) { _ in NativeReadiness() }
                    input["selectionKnown"] = "yes"
                    return NativeSampledInput(
                        plan: plan, declarations: declarations, enabled: true, foreground: true, input: input,
                        nativeRole: originalAddressedElement ? kAXTextAreaRole : nil, actionsComplete: false,
                        applicationMenu: false)
                }
            }
            unit.originalAddressedElement = originalAddressedElement
            unit.preparedWebEditor = op.preparedWebEditor
            let facts = try unit.sample(includeAncestors: true)
            let cellActivation = try kind == .replace && unit.requiresCellEditorActivation()
            let enabledRead = unit.element.map { AXAccess.read($0, kAXEnabledAttribute) }
            enabled = enabledRead?.value as? Bool
            foreground = facts.foreground
            nativeRole = unit.element.flatMap { AXAccess.read($0, kAXRoleAttribute).value as? String }
            if let contract = valueContract { try declare(.textValue(contract), supported: true) }
            input["windowRoute"] = facts.windowRoute
            if facts.windowRoute == "yes", facts.scopeRoute == "yes" {
                input["keyboardSurface"] = binding.wire["surface"]
            }
            func register(_ element: AXUIElement) throws -> String {
                try access.objects.registerNativeRoot(
                    element, app: unit.application, scope: string(binding.wire["surface"], label: "surface"))
            }
            // Preserve a provider's coarse focus report for Python's
            // semantic lookup. This is not receiver readiness: the
            // native unit still requires exact focus or a selected,
            // live-checked relationship before sending input.
            let references = try NativeReceiverEvidence.focusReferences(
                reportedFocus: facts.reportedFocus, ancestors: facts.ancestors, register: register,
                onUnavailable: { part, error in
                    diagnose("input focus observation unavailable (\(part)): \(error.description)")
                })
            input["focusedNode"] = references.focus as Any? ?? NSNull()
            input["focusAncestors"] = references.ancestors
            // No change to facts.focusReportAbsent, scope/window routes or
            // primitive readiness: an unavailable reference is not evidence of
            // no competing receiver. Selected native units recheck the target
            // and actual receiver before preparation and every dispatch.
            if let actuator {
                input["editor"] = actuator.node
                input["editorOwner"] = binding.node!
            }
            if kind == .insert, documentCommand, !requestedText.isEmpty, !op.addressedRangeEditRefused,
                plan.within.isEmpty, actuator == nil, receiver == nil, !(binding.wire["capture"] is String),
                op.conflictingKeyMenu == nil, let editing = try currentWebKitMark(unit, state: facts)
            {
                input["selectionKnown"] = "yes"
                try declare(.selectedText(editing), supported: true)
                return NativeSampledInput(
                    plan: plan, declarations: declarations, enabled: enabled, foreground: foreground,
                    input: input, nativeRole: nativeRole, actionsComplete: false, applicationMenu: false)
            }
            let textProposal = try unit.textProposal(kind: kind, text: op.request.parameters["text"] as? String, state: facts)
            let edit = unit.element.map {
                NativeSelectedTextUnit(application: unit.application, window: unit.window, element: $0,
                                       receiverRelation: unit.receiverRelation, cellEditor: unit.cellEditor)
            }
            let chromiumRange: NativeSelectedTextUnit.Contract?
            if kind == .replace, !cellActivation, originalAddressedElement {
                chromiumRange = try edit?.chromiumRangeContract()
            } else { chromiumRange = nil }
            // A focus click cannot supply a missing keyboard layout. The Chromium
            // range edit can only use the original editor when it is already ready.
            let pointerCannotEnableTyping = chromiumRange != nil && textProposal?.layoutRefusal != nil
            if !cellActivation, !pointerCannotEnableTyping, let element = unit.element,
                NativePointerFocusUnit.supportsEditorPreparation(role: nativeRole, intent: kind)
            {
                let pointer = NativePointerFocusUnit(
                    application: unit.application, window: unit.window, element: element,
                    receiverRelation: unit.receiverRelation, cellEditor: unit.cellEditor)
                let readiness = try pointer.readiness()
                // An already focused editor needs no pointer preparation.
                // Re-offering a no-op cannot establish missing editing
                // capability. Explicit focus may still confirm readiness.
                if kind == .focus || !readiness.ready {
                    declare(.pointerFocus(.editor), supported: true, readiness: { _ in readiness })
                }
            }
            if !cellActivation, kind == .replace, let element = unit.element, facts.receiver(element) != "yes",
                nativeRole == kAXIncrementorRole
            {
                let pointer = NativePointerFocusUnit(
                    application: unit.application, window: unit.window, element: element,
                    receiverRelation: unit.receiverRelation, cellEditor: unit.cellEditor, targetKind: .scalarText)
                let readiness = try pointer.readiness()
                if readiness.preparationAllowed {
                    declare(.pointerFocus(.scalarText), supported: true, readiness: { _ in readiness })
                }
            }
            if kind == .insert, nativeRole == kAXCellRole, actuator == nil, receiver == nil,
                let node = binding.node, node == op.target["node"] as? String, let element = unit.element,
                let selection = try NativeCellSelectionPreparation(
                    application: unit.application, window: unit.window, element: element).offer()
            {
                declare(.cellSelection(selection), supported: true) { _ in
                    NativeReadiness([("receiver", "unknown")], preparationOptions: [.background])
                }
            }
            let geckoTextProvider: NativeGeckoTextProvider.Proof?
            if originalAddressedElement, !cellActivation, !requestedText.isEmpty,
                kind == .insert, let element = unit.element
            {
                let observed = try NativeGeckoTextProvider.prove(
                    element: element, presenterPID: unit.application.processIdentifier, originalWindow: { unit.window })
                if let observed { op.retainGeckoTextProvider(observed) }
                geckoTextProvider = observed == op.geckoTextProvider ? observed : nil
            } else {
                geckoTextProvider = textFacts?.geckoProvider == op.geckoTextProvider ? textFacts?.geckoProvider : nil
            }
            if !cellActivation, [.insert, .replace, .paste].contains(kind), let edit {
                let providerAvailable = !originalAddressedElement || op.geckoTextProvider == nil || geckoTextProvider != nil
                if kind != .paste, providerAvailable, let contract = try chromiumRange ?? edit.contract(
                    replace: kind == .replace, text: requestedText, geckoProvider: geckoTextProvider,
                    pinnedInsertionSelection: op.keyboardInsertionSelection)
                {
                    try declare(.selectedText(contract), supported: true) { _ in try edit.readiness(contract) }
                } else {
                    let receiver = NativeReceiverPreparation(
                        application: unit.application, window: unit.window, element: edit.element,
                        receiverRelation: unit.receiverRelation, cellEditor: unit.cellEditor)
                    if let contract = receiver.contract(), try !receiver.readiness().ready {
                        // This declares only AX preparation. The public
                        // resolver selected this exact candidate;
                        // reinspection must prove any editing capability.
                        try declare(.receiverContext(contract), supported: true) { _ in try receiver.readiness() }
                    }
                }
            }
            let observedInterpreter = textProposal?.interpreter.kind ?? .noObservedWeb
            func keyboardEntry() -> NativeKeyboardTextEntry? {
                guard unit.originalAddressedElement, !cellActivation, let element = unit.element, let enabledRead else {
                    return nil
                }
                return NativeKeyboardTextEntry.read(role: nativeRole, enabled: enabledRead) {
                    AXAccess.read(element, $0)
                }
            }
            if kind == .replace {
                if let element = unit.element,
                    let selection = NativeReplacementUnit(element: element).selection(
                        preferEditingToValueSetter: valueContract?.independent == false, originalEntry: keyboardEntry)
                {
                    let textPolicy = declarations.keyboardPolicy(
                        kind: kind, selection: selection, observed: observedInterpreter)
                    let support = try unit.textTransportSupport(
                        kind: kind, text: op.request.parameters["text"] as? String, state: facts, textPolicy: textPolicy
                    )
                    if originalAddressedElement, facts.focus.map({ CFEqual($0, element) }) == true {
                        webTypingRefusal = support.webRefusal
                    }
                    // A single confirmed range edit preserves the original content and
                    // selection until its one write. The Unicode keyboard alternative
                    // would select and type separately into the same foreground client.
                    let verifiedRangeReady: Bool
                    if textProposal?.requiresForegroundTextClient == true, !op.addressedRangeEditRefused,
                        let chromiumRange, let edit {
                        verifiedRangeReady = try edit.readiness(chromiumRange).ready
                    } else { verifiedRangeReady = false }
                    let keyboardSupported = support.supported && !verifiedRangeReady
                    let readiness = try unit.readiness(
                        kind: kind, text: op.request.parameters["text"] as? String, replacement: selection,
                        state: facts, textPolicy: textPolicy)
                    input["selectionKnown"] = readiness.pending.contains("selection") ? "unknown" : "yes"
                    // A ready scalar can own its complete text protocol even
                    // when its AX tree also exposes a child editor.
                    let selected = originalAddressedElement && keyboardSupported && readiness.ready
                        && facts.receiver(element) == "yes"
                        ? NativeReplacementUnit(element: element).structuredScalarShortcut(selection) : selection
                    try declare(.keyboard(kind, selected, textPolicy), supported: keyboardSupported) { prepared in
                        try unit.readiness(
                            kind: kind, text: op.request.parameters["text"] as? String, replacement: selected,
                            prepared: prepared, state: facts, textPolicy: textPolicy)
                    }
                }
            } else {
                if kind == .insert, let element = unit.element, let entry = keyboardEntry() {
                    let provider = entry.isPlainTextControl ? geckoTextProvider : nil
                    let providerSelection = provider == nil ? nil : entry.selection(element)
                    let useQualifiedInsertion = provider != nil && NativeKeyboardUnit.needsGeckoInsertion(
                        selection: providerSelection, retained: op.keyboardInsertionSelection)
                    if useQualifiedInsertion || op.keyboardInsertionSelection != nil
                        || (AXAccess.read(element, "AXEditable").value as? Bool != true
                            && !(entry.isPlainTextControl
                                && AXAccess.writable(element, kAXFocusedAttribute).value == true))
                    {
                        let selection = provider == nil ? entry.selection(element) : providerSelection
                        // A composite without its own text protocol can still
                        // expose a separate editor through receiver resolution.
                        if selection != nil || entry.isPlainTextControl || op.keyboardInsertionSelection != nil {
                            // Preparation may establish the editor's actual caret.
                            // Pin a selection only on an already confirmed receiver.
                            if let selection, unit.exactTextEntryReceiver(facts) == "yes" {
                                op.retainKeyboardInsertionSelection(selection)
                            }
                            unit.keyboardInsertion = entry
                            unit.insertionSelection = op.keyboardInsertionSelection
                            if useQualifiedInsertion { unit.geckoInsertion = provider }
                        }
                    }
                }
                let textPolicy = declarations.keyboardPolicy(kind: kind, selection: nil, observed: observedInterpreter)
                let keyboardSupport = try unit.textTransportSupport(
                    kind: kind, key: op.request.parameters["key"] as? String,
                    text: op.request.parameters["text"] as? String, state: facts, textPolicy: textPolicy)
                if kind == .insert, let focus = facts.focus,
                    binding.node == nil || (originalAddressedElement && unit.element.map { CFEqual($0, focus) } == true)
                {
                    webTypingRefusal = keyboardSupport.webRefusal
                }
                let selectsLocalWindow = try NativeKeyboardWindowHandoff.candidate(
                    unit, kind: kind, windowScoped: documentCommand && binding.wire["rootWindow"] is String
                        && plan.within.isEmpty && actuator == nil && receiver == nil && binding.wire["capture"] is NSNull,
                    state: facts) != nil
                try declarations.declare(
                    .keyboard(kind, nil, textPolicy),
                    supported: keyboardSupport.supported
                        && (op.keyboardInsertionSelection == nil || unit.keyboardInsertion != nil),
                    enabled: enabled, keyboardInsertion: unit.keyboardInsertion, geckoKeyboardInsertion: unit.geckoInsertion,
                    pasteFocus: try NativeChromiumPasteFocus.discover(for: kind, unit: unit, state: facts)
                ) { prepared in
                    if selectsLocalWindow { return NativeReadiness() }
                    return try unit.readiness(
                        kind: kind, key: op.request.parameters["key"] as? String,
                        text: op.request.parameters["text"] as? String, prepared: prepared, state: facts,
                        textPolicy: textPolicy)
                }
            }
        } else if let node = binding.node {
            var facts: NativeElementControl.ActionFacts
            if op.intent == "action" {
                let request = try NativeObjectIntent(
                    unit: "native_action", kind: "action", parameters: op.request.parameters)
                facts = try access.objects.nativeExplicitActionFacts(node, request: request.value!)
            } else {
                facts = try access.objects.nativeActionFacts(node)
            }
            facts = try facts.resolvingDocument { try access.scopes.fixedInputWindow(binding.unit) }
            enabled = facts.enabled
            foreground = facts.foreground
            applicationMenu = facts.applicationMenuContext
            nativeRole = facts.role.flatMap { $0.isEmpty ? nil : $0 }
            actionsComplete = op.intent != "action" && facts.actions != nil
            for action in facts.actions ?? [] {
                if access.directory.applicationRoot(binding.wire["surface"] as? String ?? "")?.kind == .menuBar {
                    let readiness = try access.units.menuUnit(binding.wire).readiness(enabled: facts.enabled)
                    declarations.declare(
                        .menuAction(action.name, action.description), supported: true, enabled: facts.enabled,
                        opensMenu: op.intent == "openMenu" && facts.openMenuAction == action.name,
                        readiness: { _ in readiness })
                } else {
                    let unit = NativeInputUnit.action(action.name, action.description)
                    let document = try declarations.actionDocument(for: unit, facts: facts)
                    try declarations.declare(
                        unit, supported: !facts.applicationMenuContext, enabled: facts.enabledForAction(action.name),
                        actionDocument: document, opensMenu: op.intent == "openMenu" && facts.openMenuAction == action.name
                    ) { _ in
                        guard let document, document.selectionRequired else { return NativeReadiness() }
                        return try NativeReadiness(
                            [("receiver", document.observe() == .target ? "yes" : "unknown")],
                            preparationOptions: [.background])
                    }
                }
            }
            if op.intent == "click", access.directory.applicationRoot(binding.wire["surface"] as? String ?? "") == nil,
                !facts.applicationMenuContext
            {
                let readiness = try recordPointer(access.units.elementPointerUnit(unitTarget), nil)
                declare(.pointer(.click), supported: true, readiness: { _ in readiness })
            }
        } else {
            throw DriverError("this intent requires an element target", code: .invalidRequest)
        }
        return NativeSampledInput(
            plan: plan, declarations: declarations, enabled: enabled, foreground: foreground, input: input,
            nativeRole: nativeRole, actionsComplete: actionsComplete, applicationMenu: applicationMenu,
            webTypingRefusal: webTypingRefusal)
    }
}
