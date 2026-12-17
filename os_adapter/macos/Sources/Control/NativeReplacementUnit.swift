// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// One preselected full-text replacement recipe. The original Element and
/// receiver are owned by the surrounding operation; no editor lookup occurs.
@MainActor struct NativeReplacementUnit {
    enum Selection: Equatable {
        case range, shortcut, structuredScalarShortcut, markers, selectAll, selectedArea, protectedShortcut
        case keyboardSelectAll(NativeKeyboardTextEntry, contextualValue: Bool = false)

        func usingSelectedArea(
            _ field: NativeKeyboardTextEntry?, writable: () -> Bool = { false },
            read: (NativeKeyboardTextEntry) -> NativeTextSelection?
        ) -> Self {
            guard self == .selectAll, let range = NativeReplacementUnit.selectedAreaRange(field, read: read),
                range.full || writable() else { return self }
            return .selectedArea
        }

        var keyboardEntry: NativeKeyboardTextEntry? {
            if case .keyboardSelectAll(let entry, _) = self { return entry }
            return nil
        }

        var axContract: Selection {
            switch self {
            case .structuredScalarShortcut: return .shortcut
            case .selectedArea: return .selectAll
            default: return self
            }
        }
        // The original marker contract still owns eligibility. Only a
        // qualified native text area uses its own verified numeric range.
        var selectionAction: Selection { self == .selectedArea ? .range : axContract }
        var usesWindowCommand: Bool { axContract == .shortcut || self == .selectAll || self == .protectedShortcut || keyboardEntry != nil }
    }
    let element: AXUIElement

    func selection(preferEditingToValueSetter: Bool, originalEntry: () -> NativeKeyboardTextEntry?) -> Selection? {
        if !preferEditingToValueSetter, let selection = contract() { return selection }
        if let entry = originalEntry(), entry.isPlainTextControl, entry.selection(element) != nil {
            // Select All in the actual editor. Writing its Value or setting an
            // AX range alone may bypass the editor's editing callbacks.
            return .keyboardSelectAll(entry, contextualValue: preferEditingToValueSetter)
        }
        return preferEditingToValueSetter ? contract() : nil
    }

    func contract() -> Selection? {
        guard AXAccess.read(element, "AXEditable").value as? Bool != false else { return nil }
        let editable =
            AXAccess.read(element, "AXEditable").value as? Bool == true
            || AXAccess.writable(element, kAXValueAttribute).value == true
            || AXAccess.writable(element, kAXSelectedTextAttribute).value == true
        guard editable else { return nil }
        let role = AXAccess.read(element, kAXRoleAttribute).value as? String
        let numericSelection: Selection = role == kAXIncrementorRole ? .shortcut : .range
        let numericWritable = AXAccess.writable(element, kAXSelectedTextRangeAttribute).value == true
        // Declared readable selection is needed to verify Select All. A role,
        // focusable flag or key-post return code cannot stand in for this fact.
        var attributes: CFArray?
        guard AXUIElementCopyAttributeNames(element, &attributes) == .success, let names = attributes as? [String]
        else { return numericWritable ? numericSelection : nil }
        // A secure provider can return a synthetic zero range while withholding
        // its selection protocol. Keep the normal recipe for advertised ranges.
        if !names.contains(kAXSelectedTextRangeAttribute), role == kAXTextFieldRole,
            AXAccess.read(element, kAXSubroleAttribute).value as? String == kAXSecureTextFieldSubrole,
            AXAccess.read(element, kAXNumberOfCharactersAttribute).value is NSNumber,
            AXAccess.read(element, "AXReadOnly").value as? Bool != true,
            let prompt = AXAccess.read(element, kAXPlaceholderValueAttribute).value as? String,
            prompt.contains(where: { $0.isLetter || $0.isNumber })
        {
            return .protectedShortcut
        }
        if role == kAXTextAreaRole, names.contains(kAXSelectedTextRangeAttribute),
            names.contains(NativeTextMarkerSelection.selectedAttribute)
        {
            var parameters: CFArray?
            if AXUIElementCopyParameterizedAttributeNames(element, &parameters) == .success,
                let names = parameters as? [String], names.contains("AXUIElementForTextMarker"),
                names.contains("AXTextMarkerRangeForUIElement")
            {
                // A marker-backed editor's flattened AX count need not be its
                // editable range. Choose this one recipe before any dispatch;
                // never try it after a numeric/marker setter may have run.
                return .selectAll
            }
        }
        // Scalar editors have an active segment/caret independent of the
        // reported AX extent. Their editing command establishes whole-input
        // replacement; ordinary text and object editing retain native ranges.
        if numericWritable { return numericSelection }
        if names.contains(kAXSelectedTextRangeAttribute) { return .shortcut }
        // Editable document roots (for example designMode WebKit) may expose
        // marker ranges instead of numeric text ranges. Marker selection alone
        // is NOT editing evidence: read-only pages expose it too.
        if role == "AXWebArea",
            [
                NativeTextMarkerSelection.selectedAttribute, NativeTextMarkerSelection.startAttribute,
                NativeTextMarkerSelection.endAttribute
            ].allSatisfy(names.contains),
            AXAccess.writable(element, NativeTextMarkerSelection.selectedAttribute).value == true
        {
            return .markers
        }
        return nil
    }

    func snapshot() -> NativeTextSelection? { NativeTextSelection.read { AXAccess.read(element, $0) } }

    enum Snapshot {
        case numeric(NativeTextSelection), markers(NativeTextMarkerSelection)
        var full: Bool {
            switch self {
            case .numeric(let value): value.full
            case .markers(let value): value.full
            }
        }
        var empty: Bool {
            switch self {
            // The count field is a scalar native character extent, not a collection.
            // swiftlint:disable:next empty_count
            case .numeric(let value): value.count == 0
            case .markers(let value): value.empty
            }
        }
    }

    // The original field checks its contiguous numeric selection against
    // the current UTF-16 value. Content dispatch still needs a full range.
    nonisolated static func selectedAreaRange(
        _ field: NativeKeyboardTextEntry?, read: (NativeKeyboardTextEntry) -> NativeTextSelection?
    ) -> NativeTextSelection? {
        guard let field, field.role == kAXTextAreaRole, field.subrole == nil else { return nil }
        return read(field)
    }

    func snapshot(_ selection: Selection) -> Snapshot? {
        if selection == .selectedArea {
            let field = NativeKeyboardTextEntry.read(element)
            return Self.selectedAreaRange(field) { $0.selection(element) }.map(Snapshot.numeric)
        }
        if let entry = selection.keyboardEntry { return entry.selection(element).map(Snapshot.numeric) }
        if selection != .markers { return snapshot().map(Snapshot.numeric) }
        func parameter(_ name: String, _ value: CFTypeRef) -> AXRead<CFTypeRef> {
            var result: CFTypeRef?
            let status = AXUIElementCopyParameterizedAttributeValue(element, name as CFString, value, &result)
            return .result(status, result)
        }
        func whole() -> AXRead<CFTypeRef> {
            // These are document endpoints, hence the WebArea contract above.
            // RangeForUIElement can include a synthetic terminal paragraph
            // separator which cannot be selected in an empty editing document.
            guard let start = AXAccess.read(element, NativeTextMarkerSelection.startAttribute).value,
                let end = AXAccess.read(element, NativeTextMarkerSelection.endAttribute).value,
                CFGetTypeID(start) == AXTextMarkerGetTypeID(), CFGetTypeID(end) == AXTextMarkerGetTypeID()
            else { return .unsupported }
            return .value(
                AXTextMarkerRangeCreate(
                    nil, unsafeDowncast(start, to: AXTextMarker.self), unsafeDowncast(end, to: AXTextMarker.self)))
        }
        return NativeTextMarkerSelection.read(
            whole: whole, selected: { AXAccess.read(element, NativeTextMarkerSelection.selectedAttribute) },
            valid: { parameter("AXTextMarkerIsValid", $0).value as? Bool == true }
        ).map(Snapshot.markers)
    }

    /// A scalar ValueInterface alone is not a text editor. Require its own
    /// native character extent and one readable, writable numeric selection;
    /// a display string, toolkit identifier or role alone grants no recipe.
    static func usesScalarTextRecipe(
        selection: Selection, role: String?, characterCount: AXRead<CFTypeRef>, rangeWritable: Bool,
        before: Snapshot
    ) -> Bool {
        guard selection == .shortcut, role == kAXIncrementorRole, rangeWritable,
            case .numeric(let numeric) = before, numeric.contiguous,
            numeric.location != nil, numeric.length != nil,
            case .value(let raw) = characterCount, let number = raw as? NSNumber,
            CFGetTypeID(number) != CFBooleanGetTypeID(), let count = Int(number.stringValue), count >= 0
        else { return false }
        return count == numeric.count
    }

    func structuredScalarShortcut(_ selection: Selection) -> Selection {
        guard selection == .shortcut, let before = snapshot(selection), hasScalarTextRecipe(before) else {
            return selection
        }
        return .structuredScalarShortcut
    }

    private func hasScalarTextRecipe(_ before: Snapshot) -> Bool {
        guard AXAccess.read(element, kAXRoleAttribute).value as? String == kAXIncrementorRole else { return false }
        return Self.usesScalarTextRecipe(
            selection: .shortcut, role: kAXIncrementorRole,
            characterCount: AXAccess.read(element, kAXNumberOfCharactersAttribute),
            rangeWritable: AXAccess.writable(element, kAXSelectedTextRangeAttribute).value == true, before: before)
    }

    private func keyboardSelectionIsScoped() -> Bool {
        func owns(_ marker: AXTextMarker) -> Bool {
            var raw: CFTypeRef?
            guard
                AXUIElementCopyParameterizedAttributeValue(
                    element, "AXUIElementForTextMarker" as CFString, marker, &raw) == .success, let raw,
                CFGetTypeID(raw) == AXUIElementGetTypeID()
            else { return false }
            func known(_ value: AXRead<Bool>) -> Bool? {
                switch value {
                case .value(let value): return value
                case .unsupported, .unavailable(.noValue): return false
                default: return nil
                }
            }
            return NativeKeyboardSelection.belongs(unsafeDowncast(raw, to: AXUIElement.self), to: element) { current in
                let editable: Bool?
                switch AXAccess.read(current, "AXEditable") {
                case .value(let value): editable = value as? Bool
                case .unsupported, .unavailable(.noValue): editable = false
                default: editable = nil
                }
                let reportedEditor: AXUIElement?
                switch AXAccess.read(current, "AXEditableAncestor") {
                case .value(let raw):
                    guard CFGetTypeID(raw) == AXUIElementGetTypeID() else { return nil }
                    reportedEditor = unsafeDowncast(raw, to: AXUIElement.self)
                case .unsupported, .unavailable(.noValue): reportedEditor = nil
                default: return nil
                }
                let editing = [
                    editable, known(AXAccess.writable(current, kAXValueAttribute)),
                    known(AXAccess.writable(current, kAXSelectedTextAttribute))
                ]
                let capability: Bool? = editing.contains(true) ? true : editing.contains(nil) ? nil : false
                return .init(
                    role: AXAccess.read(current, kAXRoleAttribute).value as? String, editingCapability: capability,
                    parent: AXAccess.element(current, kAXParentAttribute), reportedEditor: reportedEditor)
            }
        }
        return NativeKeyboardSelection.isScoped(
            numeric: snapshot, selected: { AXAccess.read(element, NativeTextMarkerSelection.selectedAttribute) },
            owns: owns)
    }

    func selectRange(
        count: Int, check: @escaping @MainActor () throws -> Void, onDispatch: NativeUnitBoundary.Dispatch,
        onPosted: @MainActor () -> Void
    ) throws {
        var all = CFRange(location: 0, length: count)
        guard count >= 0, let value = AXValueCreate(.cfRange, &all) else {
            throw DriverError("cannot allocate replacement selection", code: .inputUnavailable)
        }
        try select(
            value, attribute: kAXSelectedTextRangeAttribute, check: check, onDispatch: onDispatch, onPosted: onPosted)
    }

    private func select(
        _ value: CFTypeRef, attribute: String, check: @escaping @MainActor () throws -> Void,
        onDispatch: NativeUnitBoundary.Dispatch, onPosted: @MainActor () -> Void
    ) throws {
        let status = try NativeSelectionSetter.set(
            element, attribute: attribute, value: value, check: check, onDispatch: onDispatch)
        guard status == .success else {
            throw DriverError(
                "replacement selection returned AX error \(status.rawValue); effect unknown, not retried",
                code: .executionUnknown, effect: .possible)
        }
        onPosted()
    }

    /// Recover a collapsed full selection, or a missed keyboard Select All
    /// that left the original caret untouched. Value queries can themselves
    /// change selection, so read the range last before the single range write.
    static func restoreCollapsedRange(
        original: [UInt16], fullObserved: Bool, originalCaret: NativeTextSelection? = nil,
        readText: () -> [UInt16]?,
        readRange: () -> NativeTextSelection?, validateReceiver: () async throws -> Void,
        restore: (Int) throws -> Void
    ) async throws -> Bool {
        guard !original.isEmpty, let lost = readRange(), fullObserved || lost == originalCaret,
            lost.count == original.count, lost.contiguous, lost.location != nil, lost.length == 0,
            readText() == original
        else { return false }
        try await validateReceiver()
        guard readText() == original, readRange() == lost else { return false }
        try restore(original.count)
        return true
    }

    /// Secure editors may hide the selection and present their placeholder as
    /// Value and character count. After a scoped clear, require the empty
    /// presentation before allowing any replacement characters.
    static func protectedFieldCleared(value: String?, prompt: String?, extent: Int?) -> Bool {
        guard let value, let extent, extent == value.utf16.count else { return false }
        return value.isEmpty || value == prompt && value.contains(where: { $0.isLetter || $0.isNumber })
    }

    private func protectedFieldCleared() -> Bool {
        Self.protectedFieldCleared(
            value: AXAccess.read(element, kAXValueAttribute).value as? String,
            prompt: AXAccess.read(element, kAXPlaceholderValueAttribute).value as? String,
            extent: (AXAccess.read(element, kAXNumberOfCharactersAttribute).value as? NSNumber)?.intValue)
    }

    /// Probe the live receiver before the full boundary on every invocation.
    /// A blocked target still owns the primary failure. Numeric selection
    /// invokes this inside the setter after its selection dependencies.
    static func replacementCheck(
        sample: @escaping @MainActor () throws -> Void, check: @escaping @MainActor () throws -> Void,
        contract: @escaping @MainActor () throws -> Void
    ) -> @MainActor () throws -> Void {
        {
            try RequestDiagnostics.checkCancellation()
            let receiver = Result { try sample() }
            if case .failure(let error) = receiver { try RequestDiagnostics.rethrowCancellation(error) }
            try check()
            try receiver.get()
            try contract()
        }
    }

    // A covered Chromium renderer can apply the selection while keeping its
    // old AX range. Ask its process to publish, ignore the hit object, then
    // let the next original-field sample verify the range and receiver.
    private func refreshRendererSelection(_ receiver: NativeKeyboardRecipient?, pid: pid_t) -> Bool {
        guard let receiver, receiver.pid == pid, receiver.presenter == pid,
            let focus = receiver.expectedLocalFocus, let area = focus.webArea, CFEqual(focus.element, element),
            let front = NSWorkspace.shared.frontmostApplication?.processIdentifier, front != pid,
            !Task.isCancelled, NativeKeyboardDeliveryProposal.distinctChromiumNodes(element, area) else { return false }
        return NativeChromiumWindowRead.refreshEditorSelection(element, pid: pid)
    }

    private static let selectionChecks = 12

    static func observeFullSelection(
        remaining: inout Int, validate: () async throws -> Void, selected: () -> Bool, refresh: () -> Bool,
        repair: () async throws -> Void = {},
        pause: () async throws -> Void = { try await Task.sleep(for: .milliseconds(25)) },
        pauseAfterRefresh: () async throws -> Void = { try await NativeDirectedInputDelay.wait(25) }
    ) async throws -> Bool {
        while remaining > 0 {
            remaining -= 1
            try await validate()
            if selected() { return true }
            // Reserve the second half of the same budget for confirmation.
            if remaining == selectionChecks / 2 { try await repair() }
            // Keep the original 25 ms interval. Only a requested renderer
            // publication needs a precise first wake. Every retry samples
            // the live receiver before it reads the original range again.
            if remaining == selectionChecks - 1, refresh() {
                try await pauseAfterRefresh()
            } else if remaining > 0 {
                try await pause()
            }
        }
        return false
    }

    /// Returns true only for an already-empty target replaced with empty text.
    /// Selection mutation and content delivery share one dispatch barrier. Any
    /// uncertain selection result stops here; there is no second recipe.
    func deliver(
        text: String, selection: Selection, delivery: NativeKeyboardDelivery, applicationPID: pid_t,
        check: @escaping @MainActor () throws -> Void,
        sampleReceiver: @escaping @MainActor () throws -> Void,
        onDispatch: @escaping NativeUnitBoundary.Dispatch, onPosted: @escaping @MainActor () -> Void,
        onCleanupUnknown: @escaping () -> Void, windowReceiver: NativeReplacementWindowReceiver? = nil,
        addressedWindow: AXUIElement?, background: Bool, onContentPosted: (@MainActor () -> Void)?
    ) async throws -> Bool {
        func validateContract() throws {
            let valid = if let entry = selection.keyboardEntry {
                NativeKeyboardTextEntry.read(element) == entry
            } else { contract() == selection.axContract }
            guard valid else {
                throw DriverError("replacement editing/selection contract changed", code: .inputUnavailable)
            }
        }
        func validateImmediate() throws {
            try check()
            try validateContract()
        }
        let validate = Self.replacementCheck(sample: sampleReceiver, check: check, contract: validateContract)
        let beforeSelectionMutation: @MainActor () throws -> Void = { try validateImmediate() }
        try validate()
        guard let before = snapshot(selection) else {
            throw DriverError("target text extent is unavailable; no replacement sent", code: .inputUnavailable)
        }
        if selection == .protectedShortcut {
            for key in ["super+a", "BackSpace"] {
                try await Input.preparedKey(key, delivery: delivery, validate: validate, onDispatch: onDispatch,
                                            onPosted: onPosted, onCleanupUnknown: onCleanupUnknown)
            }
            var started = false
            let requireEmpty: @MainActor () async throws -> Void = {
                try validate()
                if !started, !protectedFieldCleared() {
                    throw DriverError("the protected editor did not confirm clearing its prior text",
                                      code: .executionUnknown, effect: .possible)
                }
            }
            let until = min(RequestDiagnostics.deadline ?? .infinity, ProcessInfo.processInfo.systemUptime + 0.25)
            while !protectedFieldCleared(), ProcessInfo.processInfo.systemUptime < until {
                try validate()
                try await Task.sleep(for: .milliseconds(15))
            }
            try await requireEmpty()
            if !text.isEmpty {
                try await Input.preparedText(text, delivery: delivery, applicationPID: applicationPID,
                    validate: requireEmpty, onDispatch: onDispatch, onPosted: { started = true; onPosted() },
                    onCleanupUnknown: onCleanupUnknown)
            }
            return false
        }
        let requiresScalarProof = selection == .structuredScalarShortcut
        let scalarRecipe = selection.axContract == .shortcut && (!text.isEmpty || requiresScalarProof)
            && hasScalarTextRecipe(before)
        if requiresScalarProof && !scalarRecipe {
            throw NativeRouteUnavailable(description: "the original scalar replacement proof is unavailable")
        }
        if before.empty && text.isEmpty { return true }
        func boundedLiteral() -> [UInt16]? {
            switch AXAccess.read(element, kAXSubroleAttribute) {
            case .value(let raw):
                guard let subrole = raw as? String, subrole != kAXSecureTextFieldSubrole else { return nil }
            case .unsupported, .unavailable(.noValue): break
            default: return nil
            }
            guard let value = AXAccess.read(element, kAXValueAttribute).value as? String,
                (1...4096).contains(value.utf16.count) else { return nil }
            return Array(value.utf16)
        }
        let originalCaret: NativeTextSelection?
        if selection.keyboardEntry?.isPlainTextControl == true, case .numeric(let range) = before,
            range.contiguous, range.location != nil, range.length == 0 {
            originalCaret = range
        } else { originalCaret = nil }
        let recoveryLiteral: [UInt16]?
        if selection == .range || originalCaret != nil, case .numeric(let range) = before,
            !range.full, (1...4096).contains(range.count),
            let value = boundedLiteral(), value.count == range.count
        {
            recoveryLiteral = value
        } else { recoveryLiteral = nil }
        // Structured scalar editors can validate each intermediate character
        // and retain a segment independently of their full AX range. Establish
        // editing, a forward complete range, and one whole-string input. Qt
        // subclasses/objectNames need not expose a framework class in their
        // identifier, so the recipe uses this editor's text contract instead.
        var atomicText: Input.AtomicTextEvents?
        let usesLayoutKeys = delivery.processRecipient?.layoutText != nil
        if !text.isEmpty, scalarRecipe && !usesLayoutKeys {
            guard let events = try Input.prepareAtomicText(text, foreground: delivery.isGlobal) else {
                throw DriverError(
                    "the complete scalar replacement cannot be encoded; no replacement input sent",
                    code: .inputUnavailable)
            }
            atomicText = events
        }
        let textFragments =
            atomicText == nil && !text.isEmpty && !usesLayoutKeys
            ? try Input.prepareTextFragments(text, foreground: delivery.isGlobal) : nil
        let webKitSelection: NativeWebKitRangeInsertion.Selection? = if selection == .selectAll, let addressedWindow {
            try NativeWebKitRangeInsertion.sampleKeyboardSelection(
                element: element, window: addressedWindow, presenter: applicationPID)
        } else { nil }
        if let webKitSelection {
            try selectRange(count: webKitSelection.range.length, check: beforeSelectionMutation,
                            onDispatch: onDispatch, onPosted: onPosted)
        } else if selection.usesWindowCommand || !before.full {
            // An existing full AX range can have been set without the editor's
            // Select All command. Establish keyboard editing even in that case.
            switch (selection.selectionAction, before) {
            case (.range, .numeric(let numeric)):
                if selection == .selectedArea, AXAccess.writable(element, kAXSelectedTextRangeAttribute).value != true {
                    throw NativeRouteUnavailable(description: "the text area cannot establish a complete numeric selection")
                }
                try selectRange(count: numeric.count, check: validate, onDispatch: onDispatch, onPosted: onPosted)
            case (.markers, .markers(let markers)):
                try validate()
                try select(
                    markers.range, attribute: NativeTextMarkerSelection.selectedAttribute,
                    check: beforeSelectionMutation, onDispatch: onDispatch, onPosted: onPosted)
            case (.shortcut, .numeric), (.selectAll, .numeric), (.keyboardSelectAll, .numeric):
                try await Input.preparedKey(
                    "super+a", delivery: delivery, validate: validate, onDispatch: onDispatch, onPosted: onPosted,
                    onCleanupUnknown: onCleanupUnknown)
            default: throw DriverError("replacement selection representation changed", code: .inputUnavailable)
            }
        }
        if atomicText != nil {
            guard case .numeric(let numeric) = before else {
                throw DriverError("structured editor text extent changed", code: .inputUnavailable)
            }
            try validate()
            try selectRange(
                count: numeric.count, check: beforeSelectionMutation, onDispatch: onDispatch, onPosted: onPosted)
        }
        var fullOriginalRangeObserved = false
        func selected() -> Bool {
            if let webKitSelection {
                return webKitSelection.isCurrent { AXAccess.read(element, $0) }
            }
            // Keep the original exact numeric/full-marker proof. Some providers
            // map markers to the surrounding document even for an independently
            // editable text area. Only a shortened rich-editor selection needs
            // the additional opaque-marker ownership proof.
            if selection == .range, let recoveryLiteral {
                let range = NativeTextSelection.readBeforeRanges { AXAccess.read(element, $0) }
                if range?.full == true && range?.count == recoveryLiteral.count {
                    fullOriginalRangeObserved = true
                }
                return range?.full == true
            }
            return snapshot(selection)?.full == true || selection == .selectAll && keyboardSelectionIsScoped()
        }
        func liveRecoveryRange(_ extent: Int) -> NativeTextSelection? {
            NativeTextSelection.readRanges(textUTF16Count: extent) { AXAccess.read(element, $0) }
        }
        // Both initial verification and possible recovery consume the same
        // observation allowance and remain inside the original operation.
        var observationsRemaining = Self.selectionChecks
        var rangeRecoveryAttempted = false
        func recoverRange() async throws -> Bool {
            guard let recoveryLiteral, !rangeRecoveryAttempted,
                fullOriginalRangeObserved || originalCaret != nil
            else { return false }
            rangeRecoveryAttempted = true
            if originalCaret != nil, AXAccess.writable(element, kAXSelectedTextRangeAttribute).value != true {
                return false
            }
            return try await Self.restoreCollapsedRange(
                original: recoveryLiteral, fullObserved: fullOriginalRangeObserved, originalCaret: originalCaret,
                readText: boundedLiteral, readRange: { liveRecoveryRange(recoveryLiteral.count) },
                validateReceiver: validate,
                restore: { count in
                    try selectRange(count: count, check: beforeSelectionMutation, onDispatch: onDispatch, onPosted: onPosted)
                })
        }
        func observeFullSelection() async throws -> Bool {
            try await Self.observeFullSelection(
                remaining: &observationsRemaining, validate: validate, selected: selected,
                refresh: {
                    guard selection.selectionAction == .range, !before.full, usesLayoutKeys else { return false }
                    return refreshRendererSelection(delivery.processRecipient, pid: applicationPID)
                }, repair: {
                    if originalCaret != nil { _ = try await recoverRange() }
                })
        }
        _ = try await observeFullSelection()
        var receiverRecoveryAttempted = false
        var contentStarted = false
        func validateBeforeContent() async throws -> Bool {
            do {
                try validate()
                return false
            } catch let failure as DriverError where failure.code == .inputUnavailable {
                guard let windowReceiver, let recoveryLiteral, fullOriginalRangeObserved,
                    !receiverRecoveryAttempted, !rangeRecoveryAttempted, observationsRemaining > 1,
                    let deadline = RequestDiagnostics.deadline, deadline - ProcessInfo.processInfo.systemUptime >= 0.025
                else { throw failure }
                try validateImmediate()
                guard try windowReceiver.prepare(ifUnchanged: { boundedLiteral() == recoveryLiteral }) else {
                    throw failure
                }
                receiverRecoveryAttempted = true
                // Share the selected recipe's allowance. A different receiver
                // or desktop event ends recovery immediately; only the proved
                // Window-only transition can still settle to the original.
                while observationsRemaining > 0 {
                    observationsRemaining -= 1
                    do {
                        try validate()
                        return true
                    } catch let pending as DriverError where pending.code == .inputUnavailable {
                        guard observationsRemaining > 0, try windowReceiver.windowOnly() else { throw pending }
                    }
                    try await Task.sleep(for: .milliseconds(25))
                }
                throw failure
            }
        }
        func requireFullSelection() async throws {
            if selected() { return }
            if observationsRemaining > 0, try await recoverRange(), try await observeFullSelection() { return }
            throw DriverError(
                selection == .selectAll
                    ? "Select All did not produce a stable selection inside the addressed editor; no replacement text sent"
                    : "the target does not have a confirmed full-text selection; no replacement text sent",
                code: .inputUnavailable)
        }
        let beforeContent: @MainActor () async throws -> Void = {
            if contentStarted {
                try validate()
                return
            }
            _ = try await validateBeforeContent()
            try await requireFullSelection()
            // Selection/parent queries can call into application code. A valid
            // range is not authority to use a receiver sampled before them.
            if try await validateBeforeContent() {
                try await requireFullSelection()
                try validate()
            }
            if (rangeRecoveryAttempted || receiverRecoveryAttempted), let recoveryLiteral {
                guard boundedLiteral() == recoveryLiteral, liveRecoveryRange(recoveryLiteral.count)?.full == true else {
                    throw DriverError(
                        "the restored selection changed before replacement dispatch", code: .inputUnavailable)
                }
                if receiverRecoveryAttempted {
                    try validate()
                    guard windowReceiver?.desktopUnchanged() == true else {
                        throw DriverError("desktop input changed during receiver recovery", code: .inputUnavailable)
                    }
                }
            }
        }
        let posted: @MainActor () -> Void = {
            contentStarted = true
            onContentPosted?()
            onPosted()
        }
        if text.isEmpty {
            try await Input.preparedKey(
                "BackSpace", delivery: delivery, validate: beforeContent, onDispatch: onDispatch, onPosted: posted,
                onCleanupUnknown: onCleanupUnknown)
        } else if let atomicText {
            try await Input.preparedAtomicText(
                atomicText, delivery: delivery, applicationPID: applicationPID, validate: beforeContent,
                onDispatch: onDispatch, onPosted: posted, onCleanupUnknown: onCleanupUnknown)
        } else if let textFragments {
            for fragment in textFragments {
                try await Input.preparedAtomicText(
                    fragment, delivery: delivery, applicationPID: applicationPID, validate: beforeContent,
                    onDispatch: onDispatch, onPosted: posted, onCleanupUnknown: onCleanupUnknown)
            }
        } else {
            try await Input.preparedText(
                text, delivery: delivery, applicationPID: applicationPID, validate: beforeContent,
                onDispatch: onDispatch, onPosted: posted, onCleanupUnknown: onCleanupUnknown,
                completionEditor: background && addressedWindow != nil
                    && (selection == .selectAll || selection.keyboardEntry?.role == kAXTextAreaRole) ? element : nil)
        }
        return false
    }
}
