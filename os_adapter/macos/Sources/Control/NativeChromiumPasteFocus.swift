// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// A restored Chromium key window can retain its DOM editor and selection while the
/// Cocoa responder has gone away. A window-directed press can reconnect that exact editor.
@MainActor enum NativeChromiumPasteFocus {
    struct Proof: Equatable {
        let editor: AXUIElement
        let value: String
        let selection: NativeTextSelection
    }

    static func discover(
        for kind: NativeKeyboardIntent.Kind, unit: NativeKeyboardUnit, state: NativeReceiverSnapshot
    ) throws -> Proof? {
        guard kind == .paste, !state.foreground, state.localApplicationActive == true, state.focusReportAbsent,
            unit.receiverRelation == nil, unit.cellEditor == nil, let surface = state.window, CFEqual(surface, unit.window),
            unit.originalAddressedElement || unit.windowCommandScope && unit.element == nil,
            let id = state.reportedFocusWindowID, id == BackgroundEvents.nativeWindowID(surface)
        else { return nil }
        let pid = unit.application.processIdentifier
        func proof(_ editor: AXUIElement) -> Proof? {
            guard unit.element.map({ CFEqual($0, editor) }) != false,
                AXAccess.read(editor, kAXFocusedAttribute).value as? Bool == true,
                AXAccess.element(editor, kAXWindowAttribute).map({ CFEqual($0, surface) }) == true,
                BackgroundEvents.accessibilityProcessID(editor) == pid,
                let entry = NativeKeyboardTextEntry.read(editor), entry.isPlainTextControl,
                let selection = entry.selection(editor), let value = AXAccess.read(editor, kAXValueAttribute).value as? String
            else { return nil }
            return Proof(editor: editor, value: value, selection: selection)
        }
        // For an addressed editor, its own local focus, selection and original
        // owning window identify the receiver before any pointer preparation.
        if let editor = unit.element {
            return proof(editor)
        }
        guard let doc = try NativeChromiumDocumentFocus.onlyDocument(
            in: surface, deadline: ProcessInfo.processInfo.systemUptime + 0.15, purpose: .findEditor),
            BackgroundEvents.accessibilityProcessID(doc) == pid
        else { return nil }
        // A saved selection can identify the editor even when AppKit has lost its
        // responder. A selection alone does not confer keyboard focus.
        if let editor = selectionOwner(in: doc), let found = proof(editor) { return found }
        let deadline = ProcessInfo.processInfo.systemUptime + 0.25
        let field = try uniqueFocusedField(pageSize: 64, withinBudget: {
            try RequestDiagnostics.checkCancellation()
            return ProcessInfo.processInfo.systemUptime < deadline
        }, page: { cursor, count in
            var query: [String: Any] = ["AXSearchKey": "AXTextFieldSearchKey", "AXResultsLimit": count]
            if let cursor { query["AXStartElement"] = cursor }
            var found: CFTypeRef?
            guard AXUIElementCopyParameterizedAttributeValue(doc, "AXUIElementsForSearchPredicate" as CFString,
                      query as NSDictionary, &found) == .success else { return nil }
            return AXAccess.completeElements(found)
        }, focused: { AXAccess.read($0, kAXFocusedAttribute).value as? Bool == true })
        return field.flatMap(proof)
    }

    static func selectionOwner(in document: AXUIElement, query: NativeDocumentLocation.Query = .live) -> AXUIElement? {
        guard let raw = query.attribute(document, NativeTextMarkerSelection.selectedAttribute) else { return nil }
        return selectionOwner(in: document, range: raw, query: query)
    }

    static func selectionOwner(
        in document: AXUIElement, range raw: CFTypeRef, query: NativeDocumentLocation.Query = .live
    ) -> AXUIElement? {
        guard CFGetTypeID(raw) == AXTextMarkerRangeGetTypeID() else { return nil }
        let range = unsafeDowncast(raw, to: AXTextMarkerRange.self)
        guard let start = query.markerOwner(document, AXTextMarkerRangeCopyStartMarker(range)),
            let end = query.markerOwner(document, AXTextMarkerRangeCopyEndMarker(range)), CFEqual(start, end)
        else { return nil }
        return start
    }

    static func uniqueFocusedField(
        pageSize: Int, withinBudget: () throws -> Bool,
        page: (AXUIElement?, Int) -> [AXUIElement]?, focused: (AXUIElement) -> Bool
    ) rethrows -> AXUIElement? {
        var cursor: AXUIElement?, match: AXUIElement?
        var seen = Set<AXUIElement>()
        while try withinBudget() {
            guard let fields = page(cursor, pageSize), fields.count <= pageSize else { return nil }
            for field in fields {
                guard try withinBudget(), seen.insert(field).inserted else { return nil }
                if focused(field) {
                    guard match == nil else { return nil }
                    match = field
                }
            }
            if fields.count < pageSize { return match }
            cursor = fields.last
        }
        return nil
    }

    static func prepare(
        _ proof: Proof, unit: NativeKeyboardUnit, check: @escaping @MainActor () throws -> Void,
        onPreparation: @escaping @MainActor (String) -> Void, onCleanupUnknown: @escaping @MainActor () -> Void
    ) async throws -> Bool {
        let editor = proof.editor
        let pointer = NativeElementPointerUnit(application: unit.application, window: unit.window, element: editor)
            .requiring(.contentReceiver, exactElementHit: true)
        func receives() throws -> Bool {
            try unit.sample().receivesPreparedPasteEditor(editor)
        }
        func selection() -> CFRange? {
            guard let entry = NativeKeyboardTextEntry.read(editor), let range = entry.selection(editor),
                let location = range.location, let length = range.length else { return nil }
            return CFRange(location: location, length: length)
        }
        func validContents() -> Bool {
            AXAccess.read(editor, kAXValueAttribute).value as? String == proof.value
                && AXAccess.element(editor, kAXWindowAttribute).map { CFEqual($0, unit.window) } == true
        }
        if try receives() { return true }
        guard try pointer.conditions().readiness.ready else { return false }
        guard let originalStart = proof.selection.location, let originalLength = proof.selection.length else { return false }
        let originalRange = CFRange(location: originalStart, length: originalLength)
        var beganGesture = false
        let access = NativePointerFocusUnit.PreparationAccess(
            ready: receives, selection: { beganGesture ? selection() : originalRange }, preparePointer: {
                guard try discover(for: .paste, unit: unit, state: unit.sample()) == proof
                else { throw NativePreparationUnavailable(description: "the original web paste editor changed") }
            }, clickPointer: {
                let click = try NativePointerIntent(unit: "pointer_sequence", kind: "click",
                    parameters: ["button": "left", "count": 1], foreground: false, element: true)
                try await NativeInputActivity.$stage.withValue(.preparation) {
                    try await pointer.deliver(click, check: check, guardOperation: check, onDispatch: {
                        try check()
                        let state = try unit.sample()
                        guard state.focusReportAbsent || state.receivesPreparedPasteEditor(editor),
                            state.localApplicationActive == true, !state.foreground,
                            state.reportedFocusWindowID == BackgroundEvents.nativeWindowID(unit.window),
                            AXAccess.read(editor, kAXFocusedAttribute).value as? Bool == true, validContents()
                        else { throw NativePreparationUnavailable(description: "the paste editor changed before focus") }
                        try NativePointerFocusUnit.stopIfFocused(state.receivesPreparedPasteEditor(editor))
                        if !beganGesture {
                            guard NativeKeyboardTextEntry.read(editor)?.selection(editor) == proof.selection else {
                                throw NativePreparationUnavailable(description: "the original paste selection changed")
                            }
                            beganGesture = true
                            onPreparation("window-directed focus of original web paste editor")
                        }
                    }, onPosted: {}, onCleanupUnknown: onCleanupUnknown, delivery: .windowDirected)
                }
            }, receives: {
                guard try receives() else { return false }
                guard validContents() else {
                    throw DriverError("the original editor changed during focus; no paste sent", code: .staleTarget)
                }
                return true
            }, selectionWritable: { AXAccess.writable(editor, kAXSelectedTextRangeAttribute).value == true },
            restoreSelection: { range in
                try check()
                var retained = range
                guard try receives(), validContents(), let encoded = AXValueCreate(.cfRange, &retained) else {
                    throw DriverError("the paste editor changed before selection restoration", code: .staleTarget)
                }
                onPreparation("restore original paste selection")
                return AXMessaging.setAttributeValue(editor, kAXSelectedTextRangeAttribute as CFString, encoded)
            })
        do {
            try await NativePointerFocusUnit.prepare(intent: .paste, access: access, check: check)
            return true
        } catch is NativePreparationUnavailable where beganGesture {
            throw DriverError("editor focus was sent but the original receiver was not confirmed; no paste sent",
                              code: .inputUnavailable, effect: .possible)
        }
    }
}
