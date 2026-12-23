// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// One native selection edit on the exact selected object. The caller owns
/// semantic editor selection, scope, dependency checks and fallback policy.
@MainActor struct NativeSelectedTextUnit {
    struct Contract: Equatable {
        let role: String?
        let replace: Bool
        let geckoProvider: NativeGeckoTextProvider.Proof?
        let pinnedInsertionSelection: NativeTextSelection?
        let webKitRange: NativeWebKitRangeInsertion.Contract?
        let chromiumRange: NativeChromiumRangeReplacement.Proof?
    }
    let application: NSRunningApplication
    let window: AXUIElement
    let element: AXUIElement
    var receiverRelation: NativeReceiverRelation? = nil
    var cellEditor: NativeCellEditorHandoff? = nil

    func contract(
        replace: Bool, text: String, geckoProvider: NativeGeckoTextProvider.Proof?,
        pinnedInsertionSelection: NativeTextSelection?
    ) throws -> Contract? {
        do {
            return try qualifiedContract(
                replace: replace, text: text, geckoProvider: geckoProvider,
                pinnedInsertionSelection: pinnedInsertionSelection)
        }
        catch is NativeRouteUnavailable { return nil }
    }

    func webKitRangeContract(replace: Bool = false, currentMark: Bool = false) throws -> Contract? {
        guard receiverRelation == nil, cellEditor == nil,
            let provider = NativeSelectedTextProviderQualification.sampleWebContentIdentity(
                element: element, presenterPID: application.processIdentifier),
            let (sample, _) = try NativeWebKitRangeInsertion.sample(
                element: element, window: window, presenter: application.processIdentifier, provider: provider,
                replace: replace, currentMark: currentMark)
        else { return nil }
        return Contract(
            role: sample.role, replace: replace, geckoProvider: nil, pinnedInsertionSelection: nil,
            webKitRange: sample, chromiumRange: nil)
    }

    func chromiumRangeContract() throws -> Contract? {
        guard receiverRelation == nil, cellEditor == nil else { return nil }
        do {
            guard let proof = try NativeChromiumRangeReplacement.sample(
                element: element, window: window, application: application)
            else { return nil }
            return Contract(
                role: nil, replace: true, geckoProvider: nil, pinnedInsertionSelection: nil,
                webKitRange: nil, chromiumRange: proof)
        } catch is NativeRouteUnavailable {
            try RequestDiagnostics.checkCancellation()
            return nil
        } catch let error as DriverError where [.inputUnavailable, .observationIncomplete].contains(error.code) {
            try RequestDiagnostics.checkCancellation()
            return nil
        }
    }

    private func qualifiedContract(
        replace: Bool, text: String, geckoProvider: NativeGeckoTextProvider.Proof?,
        pinnedInsertionSelection: NativeTextSelection?
    ) throws -> Contract? {
        guard let role = AXAccess.read(element, kAXRoleAttribute).value as? String, !role.isEmpty,
            AXAccess.read(element, "AXEditable").value as? Bool != false,
            AXAccess.writable(element, kAXSelectedTextAttribute).value == true,
            !replace || AXAccess.writable(element, kAXSelectedTextRangeAttribute).value == true
        else { return nil }
        let current = Contract(
            role: role, replace: replace, geckoProvider: geckoProvider,
            pinnedInsertionSelection: geckoProvider == nil || replace ? nil : pinnedInsertionSelection,
            webKitRange: nil, chromiumRange: nil)
        if geckoProvider != nil {
            let value = AXAccess.read(element, kAXValueAttribute).value as? String
            let selection = replace ? nil : NativeTextSelection.readBeforeRanges { AXAccess.read(element, $0) }
            guard NativeGeckoTextProvider.permitsSelectedText(
                replace: replace, text: text, value: value, selection: selection,
                pinnedSelection: current.pinnedInsertionSelection)
            else {
                throw NativeRouteUnavailable(
                    description: "the proved selected-text setter cannot preserve this edit's extent or caret")
            }
        }
        // The keyboard recipe owns selection on marker-backed rich editors.
        // Offering a ready numeric SelectedText setter would bypass that plan
        // before its Command-key window route has been prepared.
        if replace, NativeReplacementUnit(element: element).contract() == .selectAll { return nil }
        if let excluded = try NativeSelectedTextProviderQualification.sampleChromiumWeb(element: element) {
            diagnose(excluded.diagnostic)
            throw NativeRouteUnavailable(
                description: "the original Chromium Web provider does not handle AXSelectedText content edits")
        }
        if let excluded = NativeSelectedTextProviderQualification.sampleWebContentIdentity(
            element: element, presenterPID: application.processIdentifier)
        {
            diagnose(excluded.diagnostic)
            try NativeSelectedTextProviderQualification.requireAvailable(excluded)
        }
        return current
    }

    func readiness(_ expected: Contract) throws -> NativeReadiness {
        if expected.webKitRange != nil { return NativeReadiness() }
        if expected.chromiumRange != nil {
            let foreground = BackgroundTarget(application).isForeground
            let receiver = try foreground && NativeChromiumRangeReplacement.ready(
                element: element, window: window, application: application)
            return Self.chromiumRangeReadiness(foreground: foreground, receiverReady: receiver)
        }
        let current = try NativeReceiverSnapshot.read(
            application: application, window: window, receiverRelation: receiverRelation)
        if let cellEditor {
            guard let owned = try cellEditor.association(current), CFEqual(owned.editor, element) else {
                // No established association to the original control.
                return NativeReadiness([("receiver", "no")])
            }
        }
        let receiver = current.receiver(element)
        // Insertion uses the editor's current selection; it does not need the
        // whole value or a readable extent. Full replacement does.
        let preparations: [NativePreparationMode] = [.background]
        if !expected.replace {
            return NativeReadiness([("receiver", receiver)], preparationOptions: preparations)
        }
        let selection = NativeTextSelection.read { AXAccess.read(element, $0) }
        let known = selection.map { $0.contiguous && $0.location != nil && $0.length != nil } ?? false
        return NativeReadiness(
            [("receiver", receiver), ("selection", known ? "yes" : "unknown")], preparationOptions: preparations)
    }

    static func chromiumRangeReadiness(foreground: Bool, receiverReady: Bool) -> NativeReadiness {
        guard foreground else { return NativeReadiness([("foreground", "no")]) }
        return receiverReady ? NativeReadiness() : NativeReadiness([("receiver", "no")])
    }

    private func validate(_ expected: Contract, text: String, check: @MainActor () throws -> Void) throws {
        try check()
        guard AXAccess.read(element, kAXEnabledAttribute).value as? Bool != false
        else { throw DriverError("the selected native text-edit contract changed", code: .inputUnavailable) }
        try BackgroundTarget(application).validate(input: true)
        try RequestDiagnostics.checkCancellation()
        let provider = try expected.geckoProvider == nil
            ? nil : NativeGeckoTextProvider.prove(
                element: element, presenterPID: application.processIdentifier, originalWindow: { window })
        guard provider == expected.geckoProvider else {
            throw NativeRouteUnavailable(description: "the original selected-text provider proof is unavailable")
        }
        guard try qualifiedContract(
            replace: expected.replace, text: text, geckoProvider: provider,
            pinnedInsertionSelection: expected.pinnedInsertionSelection) == expected
        else {
            throw DriverError("the selected native text-edit contract changed", code: .inputUnavailable)
        }
    }

    func prepare(
        _ expected: Contract, text: String, handoff: NativeReceiverFocusHandoff?,
        check: @escaping @MainActor () throws -> Void,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void,
        beforeFocus: NativeReceiverPreparation.BeforeFocus?
    ) async throws {
        guard expected.webKitRange == nil, expected.chromiumRange == nil else {
            throw DriverError("the selected AX range edit has no receiver preparation", code: .invalidRequest)
        }
        let receiver = NativeReceiverPreparation(
            application: application, window: window, element: element, receiverRelation: receiverRelation,
            cellEditor: cellEditor, handoff: handoff)
        try await receiver.prepare(
            check: { try validate(expected, text: text, check: check) },
            ready: { try readiness(expected).ready }, onPreparation: onPreparation, onCleanupUnknown: onCleanupUnknown,
            beforeFocus: beforeFocus)
    }

    func deliverWebKitRange(
        _ expected: NativeWebKitRangeInsertion.Contract, text: String, check: () throws -> Void,
        onDispatch: NativeUnitBoundary.Dispatch, onPosted: () -> Void
    ) throws -> NativeElementControl.ActionResult {
        try validateText(text)
        try check()
        try BackgroundTarget(application).validate(input: true)
        let configured = AXMessaging.configure(element)
        guard configured == .success else {
            if configured == .invalidUIElement, expected.markedField == nil {
                throw DriverError("the addressed WebKit field expired", code: .staleTarget)
            }
            throw NativeRouteUnavailable(description: "the addressed WebKit range edit's AX timeout could not be configured")
        }
        func sample() throws -> NativeWebKitRangeInsertion.Selection {
            if let editor = expected.markedField {
                let state = try NativeReceiverSnapshot.read(application: application, window: window)
                guard let focus = NativeWebKitRangeInsertion.currentEditor(state, in: window, discover: {
                    NativeHostedKeyboardFocus.localTextFocus(editor, in: window) ? editor : nil
                }), CFEqual(focus, editor)
                else { throw NativeRouteUnavailable(description: "the marked WebKit editor is no longer current") }
            }
            guard let provider = NativeSelectedTextProviderQualification.sampleWebContentIdentity(
                element: element, presenterPID: application.processIdentifier), provider == expected.provider,
                let (current, selection) = try NativeWebKitRangeInsertion.sample(
                    element: element, window: window, presenter: application.processIdentifier, provider: provider,
                    replace: expected.replace, currentMark: expected.markedField != nil),
                current == expected
            else {
                throw NativeRouteUnavailable(description: "the original WebKit field or its exact text range is unavailable")
            }
            return selection
        }
        // Impact sampling can query the desktop. Keep it before the last
        // receiver check and account for a refusal without claiming invocation.
        let attribute = NativeWebKitRangeInsertion.attribute
        var effect = NativeInputActivity.beginAccessibility(
            element, mechanism: attribute, focus: false, window: expected.window)
        defer { effect?.returned(nativeInvoked: false) }
        return try NativeWebKitRangeInsertion.deliver(
            sample: sample, text: text, onDispatch: onDispatch, onPosted: onPosted, invoke: { parameters in
                var reply: CFTypeRef?
                let status = AXUIElementCopyParameterizedAttributeValue(element, attribute as CFString, parameters, &reply)
                effect?.returned(status: Int(status.rawValue))
                effect = nil
                return (status, reply)
            }, observe: {
                guard (try? RequestDiagnostics.checkCancellation()) != nil,
                    BackgroundEvents.accessibilityProcessID(element) == expected.provider.process.pid
                else { return nil }
                return AXAccess.read(element, kAXValueAttribute).value as? String
            })
    }

    /// Selection mutation and content mutation share the dispatch barrier. An
    /// uncertain setter result is not permission to send the text via keys.
    func deliver(
        _ expected: Contract, text: String, check: @escaping @MainActor () throws -> Void,
        onDispatch: @escaping NativeUnitBoundary.Dispatch, onPosted: @escaping @MainActor () -> Void
    ) async throws -> Bool {
        try validateText(text)
        let ready: @MainActor () throws -> Void = {
            try validate(expected, text: text, check: check)
            guard try readiness(expected).ready else {
                throw DriverError(
                    "native editor receiver or selection changed; no further text sent", code: .inputUnavailable)
            }
        }
        try ready()
        if !expected.replace && text.isEmpty { return true }
        if expected.replace {
            let selection = NativeReplacementUnit(element: element)
            guard let before = selection.snapshot() else {
                throw DriverError("target text extent is unavailable", code: .inputUnavailable)
            }
            // The count field is a scalar native character extent, not a collection.
            // swiftlint:disable:next empty_count
            if before.count == 0 && text.isEmpty { return true }
            if !before.full {
                try selection.selectRange(count: before.count, check: ready, onDispatch: onDispatch, onPosted: onPosted)
            }
            for attempt in 0..<12 {
                try ready()
                if selection.snapshot()?.full == true { break }
                if attempt < 11 { try await Task.sleep(for: .milliseconds(25)) }
            }
        }
        try Self.write(
            text, into: element, check: {
                try ready()
                if expected.replace, NativeReplacementUnit(element: element).snapshot()?.full != true {
                    throw DriverError(
                        "the editor does not have a confirmed full-text selection; no replacement text sent",
                        code: .inputUnavailable)
                }
            }, onDispatch: onDispatch, onPosted: onPosted)
        return false
    }

    /// The caller proves its receiver or addressed document and live selection.
    static func write(
        _ text: String, into element: AXUIElement, check: @escaping @MainActor () throws -> Void,
        onDispatch: NativeUnitBoundary.Dispatch, onPosted: () -> Void
    ) throws {
        let status = try NativeSelectionSetter.set(
            element, attribute: kAXSelectedTextAttribute, value: text as CFString, check: check, onDispatch: onDispatch)
        guard status == .success else {
            throw DriverError(
                "native selected-text edit returned AX error \(status.rawValue); effect unknown, not retried",
                code: .executionUnknown, effect: .possible)
        }
        onPosted()
    }
}
