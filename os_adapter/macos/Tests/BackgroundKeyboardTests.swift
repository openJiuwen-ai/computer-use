// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import Carbon
import XCTest
@testable import ComputerUseDriver

@MainActor final class BackgroundKeyboardTests: XCTestCase {
    func testWebDocumentNeedsItsOwnWritableEditingRange() {
        let accepts = NativeKeyboardTextEntry.editingDocument(ownsEditableRange:valueWritable:selectedTextWritable:)
        XCTAssertTrue(accepts(true, true, true))
        XCTAssertFalse(accepts(false, true, true))
        XCTAssertFalse(accepts(true, false, true))
        XCTAssertFalse(accepts(true, true, false))
    }

    func testActiveInputModeCannotBorrowItsUnderlyingLayoutForWebText() throws {
        let active = try XCTUnwrap(TISCopyCurrentKeyboardInputSource()?.takeRetainedValue())
        let type = try XCTUnwrap(TISGetInputSourceProperty(active, kTISPropertyInputSourceType))
        if !CFEqual(unsafeBitCast(type, to: CFString.self), kTISTypeKeyboardLayout) {
            XCTAssertNil(Input.LayoutText.Source.current())
            XCTAssertNil(Input.LayoutText.plan("RICHz"))
        } else {
            XCTAssertEqual(Input.LayoutText.Source.current(), Input.LayoutText.Source.read(active))
        }
    }

    func testLiteralLayoutKeysRequireTheEntireTextAndUseTheResolvedKeyAndModifiers() throws {
        let source = try XCTUnwrap(TISCopyCurrentASCIICapableKeyboardLayoutInputSource()?.takeRetainedValue())
        let layout = try XCTUnwrap(Input.LayoutText.Source.read(source))
        XCTAssertNil(Input.LayoutText.plan("a", source: nil))
        XCTAssertNil(Input.LayoutText.plan("a🙂", source: layout))
        XCTAssertNil(Input.LayoutText.plan("a\n", source: layout))
        let plan = try XCTUnwrap(Input.LayoutText.plan("a A", source: layout))
        let eventSource = try XCTUnwrap(CGEventSource(stateID: .privateState))
        let (down, up) = try plan.events(for: "A", source: eventSource)
        XCTAssertEqual(down.type, .keyDown)
        XCTAssertEqual(up.type, .keyUp)
        let uppercase = try XCTUnwrap(plan.keys["A"])
        XCTAssertEqual(down.flags, uppercase.1)
        XCTAssertEqual(up.flags, uppercase.1)
        XCTAssertEqual(down.getIntegerValueField(.keyboardEventKeycode), Int64(uppercase.0))
        XCTAssertEqual(up.getIntegerValueField(.keyboardEventKeycode), Int64(uppercase.0))
        XCTAssertEqual(down.getIntegerValueField(.keyboardEventKeyboardType), Int64(layout.keyboardType))
    }

    func testDirectGermanLayoutKeysCanTypeUmlautsWithoutAUnicodePayload() throws {
        let filter = [kTISPropertyInputSourceID as String: "com.apple.keylayout.German"] as CFDictionary
        let installed = TISCreateInputSourceList(filter, true)?.takeRetainedValue() as? [TISInputSource]
        guard let source = installed?.first, let german = Input.LayoutText.Source.read(source)
        else { throw XCTSkip("German system keyboard layout unavailable") }
        let direct = try XCTUnwrap(Input.LayoutText.plan("Ärger", source: german))
        XCTAssertEqual(direct.keys["Ä"]?.1, .maskShift)
        XCTAssertNil(Input.LayoutText.plan("Ä🙂", source: german))
    }

    func testBackgroundWebTextNeedsLayoutKeysEvenForAnIdentifiedProvider() throws {
        let window = AXUIElementCreateApplication(901), editor = AXUIElementCreateApplication(902)
        let area = AXUIElementCreateApplication(903)
        var unit = NativeKeyboardUnit(application: .current, window: window, element: editor)
        unit.originalAddressedElement = true
        let state = NativeReceiverSnapshot(windowRoute: "yes", focus: editor, ancestors: [], foreground: false,
            window: window, surface: window, scopeRoute: "yes", rawFocus: editor, rawFocusOwner: window, rawLocalFocus: true)
        let value = try XCTUnwrap(unit.textProposal(kind: .insert, text: "甲🙂", state: state,
            textEditor: { _ in true }, read: { _, _, _, _ in
                .init(interpreter: .init(kind: .localWeb, area: area, complete: true))
            }))
        XCTAssertNotNil(value.layoutRefusal, "An application/framework name cannot prove the user's text input client")
        XCTAssertTrue(value.processTextUnavailable, "a missing layout cannot authorize a temporary foreground switch")
        unit.geckoInsertion = .init(element: editor, document: area, window: window, pid: unit.application.processIdentifier)
        unit.keyboardInsertion = .init(role: kAXTextFieldRole, subrole: kAXSearchFieldSubrole)
        let gecko = try XCTUnwrap(unit.textProposal(kind: .insert, text: "甲🙂", state: state,
            textEditor: { _ in true }, read: { _, _, _, _ in
                .init(interpreter: .init(kind: .localWeb, area: area, complete: true))
            }))
        XCTAssertTrue(gecko.processTextUnavailable, "marker-debug metadata does not identify a process-local Unicode interpreter")
    }

    func testBackgroundUnicodeInsertionIntoAnIdentifiedEditingHost() throws {
        let window = AXUIElementCreateApplication(901), editor = AXUIElementCreateApplication(902)
        let area = AXUIElementCreateApplication(903)
        let state = NativeReceiverSnapshot(windowRoute: "yes", focus: editor, ancestors: [], foreground: false,
            window: window, surface: window, scopeRoute: "yes", rawFocus: editor, rawFocusOwner: window,
            rawLocalFocus: true, localReceiverWindowID: 17, localApplicationActive: true)
        for addressed in [true, false] {
            var unit = NativeKeyboardUnit(application: .current, window: window, element: addressed ? editor : nil)
            unit.originalAddressedElement = addressed
            func proposal(_ kind: NativeKeyboardIntent.Kind, supported: Bool) throws -> NativeKeyboardDeliveryProposal {
                try XCTUnwrap(unit.textProposal(kind: kind, text: "天坛🙂", state: state, textEditor: { _ in true },
                    backgroundEditingHost: { field, web, _ in
                        supported && CFEqual(field, editor) && CFEqual(web, area)
                    }, layoutPlan: { _ in nil },
                    read: { _, _, _, _ in .init(interpreter: .init(kind: .localWeb, area: area, complete: true)) }))
            }
            let insertion = try proposal(.insert, supported: true)
            XCTAssertEqual(insertion.unicodeClient, .localEditingHost)
            XCTAssertEqual(insertion.qualifiedLocalEditor, editor)
            XCTAssertTrue(try proposal(.insert, supported: false).processTextUnavailable)
            XCTAssertTrue(try proposal(.replace, supported: true).processTextUnavailable)
        }
    }

    private let asciiLayout: @MainActor (String) -> Input.LayoutText? = { text in
        guard let source = TISCopyCurrentASCIICapableKeyboardLayoutInputSource()?.takeRetainedValue() else { return nil }
        return Input.LayoutText.plan(text, source: Input.LayoutText.Source.read(source))
    }

    func testFocusedEditorMembershipAfterScrollAreaReplacement() throws {
        enum Node: Hashable { case window, group, oldScrollArea, newContainer, webArea, editor, otherEditor }
        let captured: [Node] = [.window, .group, .oldScrollArea, .webArea, .editor]
        var children: [Node: [Node]] = [.window: [.group], .group: [.oldScrollArea],
                                        .oldScrollArea: [.webArea], .webArea: [.editor]]
        func capturedPathMatches() -> Bool {
            ObservedPath.matches(captured, root: .window, same: ==, children: { children[$0] ?? [] })
        }
        func currentMembership() throws -> NativeContainment.Evidence {
            try NativeContainment.check(leaf: Node.editor, within: [.window, .webArea], same: ==,
                                        parent: { _ in nil }, children: { children[$0] ?? [] }, check: {})
        }
        XCTAssertTrue(capturedPathMatches())
        children[.group] = [.newContainer]
        children[.newContainer] = [.webArea]
        XCTAssertFalse(capturedPathMatches())
        XCTAssertEqual(try currentMembership(), .confirmed)

        children[.webArea] = [.otherEditor]
        children[.group] = [.newContainer, .editor]
        XCTAssertEqual(try currentMembership(), .changed, "the original editor must still belong to the same WebArea")
    }

    func testDeepFocusedPlainChromiumInsertionRetainsOriginalWindow() throws {
        let path = (0..<35).map { AXUIElementCreateApplication(pid_t(10_000 + $0)) }
        let editor = path[0], area = path[26], scrollArea = path[27], window = path[34]
        let sibling = AXUIElementCreateApplication(10_035)
        let presenter: pid_t = 10_000
        var unit = NativeKeyboardUnit(application: .current, window: window, element: editor)
        unit.originalAddressedElement = true
        let state = NativeReceiverSnapshot(
            windowRoute: "yes", focus: editor, ancestors: [], foreground: true, window: window,
            surface: window, scopeRoute: "yes", rawFocus: editor, rawFocusOwner: window, rawLocalFocus: true)

        func proposal(_ ancestry: [AXUIElement]) throws -> NativeKeyboardDeliveryProposal {
            try XCTUnwrap(unit.textProposal(
                kind: .insert, text: "Northwind Sync", state: state, textEditor: { leaf in
                    XCTAssertTrue(CFEqual(leaf, editor))
                    return true
                }, layoutPlan: asciiLayout, read: { selected, original, _, _ in
                    try .init(interpreter: NativeKeyboardInterpreterEvidence.classify(
                        editor: selected, window: original, presenter: presenter, same: CFEqual,
                        role: { node in
                            if CFEqual(node, editor) { return kAXTextAreaRole }
                            if CFEqual(node, area) { return "AXWebArea" }
                            if CFEqual(node, scrollArea) { return kAXScrollAreaRole }
                            if CFEqual(node, window) || CFEqual(node, sibling) { return kAXWindowRole }
                            return kAXGroupRole
                        }, owner: { _ in presenter }, actualPID: { _ in presenter },
                        parent: { node in
                            guard let index = ancestry.firstIndex(where: { CFEqual($0, node) }),
                                  index + 1 < ancestry.count else { return .unavailable }
                            return .value(ancestry[index + 1])
                        }))
                }))
        }

        let shallow = try proposal([editor, area, scrollArea, window])
        XCTAssertTrue(shallow.permitsQualifiedLocalInsertion)
        let deep = try proposal(path)
        XCTAssertEqual(deep.interpreter.kind, .localWeb)
        XCTAssertTrue(deep.qualifiedLocalEditor.map { CFEqual($0, editor) } == true)

        for otherPath in [Array(path.dropLast()) + [sibling], Array(path.dropLast()) + [area]] {
            let rejected = try proposal(otherPath)
            XCTAssertTrue(rejected.unavailable)
            XCTAssertTrue(rejected.interpreter.area.map { CFEqual($0, area) } == true)
            XCTAssertFalse(rejected.permitsQualifiedLocalInsertion)
        }
    }

    func testFocusedPlainChromiumInsertionWithMissingWindowIDsAtWebAreaParentGap() throws {
        let window = AXUIElementCreateApplication(901), area = AXUIElementCreateApplication(902)
        let editor = AXUIElementCreateApplication(903), group = AXUIElementCreateApplication(904)
        var unit = NativeKeyboardUnit(application: .current, window: window, element: editor)
        unit.originalAddressedElement = true
        let state = NativeReceiverSnapshot(
            windowRoute: "yes", focus: editor, ancestors: [], foreground: false, window: window,
            surface: window, scopeRoute: "yes", rawFocus: editor, rawFocusOwner: window, rawLocalFocus: true)
        let presenter: pid_t = 901, originalID: UInt32 = 17
        var failure = NativeKeyboardInterpreterEvidence.ParentQueryFailure.noValue
        var gapAtArea = true
        func identity(_ id: UInt32?) -> NativeKeyboardInterpreterEvidence.DirectWindowFacts {
            .init(id: id, publicPID: presenter, actualPID: presenter)
        }
        func proposal(editorID: UInt32? = nil, areaID: UInt32? = nil, forward: Bool = true, linksAgree: Bool = true)
            throws -> NativeKeyboardDeliveryProposal
        {
            try XCTUnwrap(unit.textProposal(
                kind: .insert, text: "x", state: state,
                localScope: { leaf, document, original in
                    XCTAssertTrue(CFEqual(leaf, editor) && CFEqual(document, area) && CFEqual(original, window))
                    return .init(original: identity(originalID), editor: identity(editorID), area: identity(areaID),
                                 linksAgree: linksAgree, provedForwardMembership: forward)
                }, textEditor: { _ in true }, layoutPlan: asciiLayout, read: { selected, original, _, _ in
                    try .init(interpreter: NativeKeyboardInterpreterEvidence.classify(
                        editor: selected, window: original, presenter: presenter, same: { CFEqual($0, $1) },
                        role: { node in
                            if CFEqual(node, area) { return "AXWebArea" }
                            return CFEqual(node, editor) ? kAXTextFieldRole : kAXGroupRole
                        }, owner: { _ in presenter }, actualPID: { _ in presenter },
                        parent: { node in
                            if CFEqual(node, editor) { return .value(area) }
                            if CFEqual(node, area), !gapAtArea { return .value(group) }
                            return .queryUnavailable(failure)
                        }))
                }))
        }

        let admitted = try proposal()
        XCTAssertEqual(admitted.interpreter.kind, .localWeb)
        XCTAssertTrue(admitted.qualifiedLocalEditor.map { CFEqual($0, editor) } == true)
        XCTAssertTrue(try proposal(editorID: originalID).permitsQualifiedLocalInsertion)
        XCTAssertTrue(try proposal(areaID: originalID).permitsQualifiedLocalInsertion)
        XCTAssertTrue(try proposal(forward: false).unavailable)
        XCTAssertTrue(try proposal(linksAgree: false).unavailable)
        XCTAssertTrue(try proposal(editorID: 18).unavailable)
        XCTAssertTrue(try proposal(areaID: 18).unavailable)

        gapAtArea = false
        XCTAssertTrue(try proposal().unavailable, "a missing parent above the WebArea has a different cause")
        gapAtArea = true
        for otherFailure in [NativeKeyboardInterpreterEvidence.ParentQueryFailure.unsupported, .cannotComplete] {
            failure = otherFailure
            XCTAssertTrue(try proposal().unavailable)
        }
        XCTAssertTrue(try proposal(editorID: originalID, areaID: originalID, forward: false).permitsQualifiedLocalInsertion)
    }

    func testExplicitPlainChromiumInsertWithProvenPhysicalWindowSurvivesPostAreaParentFailure() throws {
        let window = AXUIElementCreateApplication(901), editor = AXUIElementCreateApplication(902)
        let area = AXUIElementCreateApplication(903)
        var unit = NativeKeyboardUnit(application: .current, window: window, element: editor)
        unit.originalAddressedElement = true
        let state = NativeReceiverSnapshot(
            windowRoute: "yes", focus: editor, ancestors: [], foreground: false, window: window,
            surface: window, scopeRoute: "yes", rawFocus: editor, rawFocusOwner: window, rawLocalFocus: true)
        let presenter: pid_t = 901 // The XCTest process may have no LaunchServices identity.
        let exact = NativeKeyboardInterpreterEvidence.DirectWindowFacts(id: 17, publicPID: presenter, actualPID: presenter)
        var facts = NativeKeyboardInterpreterEvidence.LocalScopeFacts(
            original: exact, editor: exact, area: exact, linksAgree: true)
        var stateNow = state
        var hosted = true
        var parentQuery: NativeKeyboardInterpreterEvidence.Parent<AXUIElement> = .queryUnavailable(.noValue)
        func proposal(_ kind: NativeKeyboardIntent.Kind = .insert) throws -> NativeKeyboardDeliveryProposal? {
            try unit.textProposal(
                kind: kind, text: "Northwind Sync", state: stateNow,
                localScope: { leaf, document, original in
                    XCTAssertTrue(CFEqual(leaf, editor) && CFEqual(document, area) && CFEqual(original, window))
                    return facts
                }, textEditor: { _ in hosted }, layoutPlan: asciiLayout
            ) { selected, original, _, _ in
                try .init(interpreter: NativeKeyboardInterpreterEvidence.classify(
                    editor: selected, window: original, presenter: presenter, same: { CFEqual($0, $1) },
                    role: { CFEqual($0, area) ? "AXWebArea" : kAXTextFieldRole },
                    owner: { _ in presenter }, actualPID: { _ in presenter },
                    parent: { CFEqual($0, editor) ? .value(area) : parentQuery }))
            }
        }
        func unavailable() throws -> Bool { try XCTUnwrap(proposal()).unavailable }

        let admitted = try XCTUnwrap(proposal())
        XCTAssertEqual(admitted.interpreter.kind, .localWeb)
        XCTAssertTrue(admitted.permitsQualifiedLocalInsertion)
        XCTAssertTrue(try XCTUnwrap(proposal(.replace)).unavailable)
        XCTAssertNil(try proposal(.key))

        facts = .init(original: exact, editor: exact,
            area: .init(id: 18, publicPID: presenter, actualPID: presenter), linksAgree: true)
        XCTAssertTrue(try unavailable(), "a WebArea in a sibling window cannot authorize insertion")
        facts = .init(original: exact, editor: exact,
            area: .init(id: 17, publicPID: presenter, actualPID: presenter + 1), linksAgree: true)
        XCTAssertTrue(try unavailable(), "the physical window alone cannot authorize a different service")
        facts = .init(original: exact, editor: exact, area: exact, linksAgree: false)
        XCTAssertTrue(try unavailable(), "a contradictory explicit AXWindow or top-level link wins")
        facts = .init(original: exact, editor: exact, area: exact, linksAgree: true)
        stateNow.rawFocus = area
        XCTAssertTrue(try unavailable(), "a different current focus cannot authorize the original editor")
        stateNow = state
        hosted = false
        XCTAssertTrue(try unavailable(), "provider and plain text qualification still apply")
        hosted = true
        parentQuery = .unavailable
        XCTAssertTrue(try unavailable(), "only typed parent failures allow the continuation")
    }

    func testScopedTextProposalDoesNotBorrowKnownSiblingWebFocus() throws {
        let target = AXUIElementCreateApplication(901), sibling = AXUIElementCreateApplication(902)
        let webField = AXUIElementCreateApplication(903), webArea = AXUIElementCreateApplication(904)
        let nativeField = AXUIElementCreateApplication(905)
        let unit = NativeKeyboardUnit(application: .current, window: target, element: nil)
        var state = NativeReceiverSnapshot(
            windowRoute: "no", focus: nil, ancestors: [], foreground: false, window: target,
            focusedWindowRead: .value(sibling), rawFocus: webField, rawFocusOwner: sibling, rawLocalFocus: true)
        func proposal() throws -> NativeKeyboardDeliveryProposal {
            try XCTUnwrap(unit.textProposal(kind: .insert, text: "中🙂", state: state, read: { editor, window, presenter, _ in
                XCTAssertTrue(CFEqual(window, target))
                return try .init(interpreter: NativeKeyboardInterpreterEvidence.classify(
                    editor: editor, window: window, presenter: presenter, same: { CFEqual($0, $1) },
                    role: { node in
                        if CFEqual(node, webArea) { return "AXWebArea" }
                        if CFEqual(node, sibling) { return kAXWindowRole }
                        return kAXTextFieldRole
                    }, owner: { _ in presenter }, actualPID: { _ in presenter + 1 }, parent: { node in
                        if CFEqual(node, webField) { return .value(webArea) }
                        if CFEqual(node, webArea) { return .value(sibling) }
                        return CFEqual(node, nativeField) ? .value(target) : .unavailable
                    }))
            }))
        }
        XCTAssertEqual(try proposal().interpreter.kind, .noObservedWeb)
        XCTAssertFalse(try proposal().unavailable)
        XCTAssertEqual(state.receiver(nil), "no", "ignoring sibling evidence does not make delivery ready")

        state.relatedEditor = nativeField
        XCTAssertTrue(try proposal().interpreter.complete, "an explicitly related editor outranks provisional focus")
        state.relatedEditor = nil

        state.rawFocusOwner = nil
        XCTAssertEqual(try proposal().interpreter.kind, .observedWebOwnershipUnknown)
        XCTAssertTrue(try proposal().unavailable, "preserve Web evidence when ownership was not excluded")

        state.rawFocus = nativeField
        state.rawFocusOwner = target
        XCTAssertTrue(try proposal().interpreter.complete, "sample the target's editor discovered after handoff")
        XCTAssertFalse(try proposal().unavailable)

        state.rawFocus = nil
        XCTAssertEqual(try proposal().interpreter.kind, .noObservedWeb)
    }

    func testSymbolicWindowCommandRetainsProvedForegroundPreparationBeforeEndpointResolves() throws {
        let host: pid_t = 901, service: pid_t = 902
        let panel = AXUIElementCreateApplication(host), child = AXUIElementCreateApplication(service)
        let unresolvedFocus = AXUIElementCreateApplication(903)
        let mapping = WindowGeometry.WindowMapping(id: 17, pid: host, frame: .zero, title: nil, width: 10, height: 10)
        var query = NativeKeyboardRecipient.Queries()
        query.focusReport = { _ in .element(unresolvedFocus) }
        query.actualPID = { CFEqual($0, child) ? service : nil }
        query.belongs = { object, scope in CFEqual(object, child) && scope.pid == host && scope.id == mapping.id }
        query.endpoint = { CFEqual($0, child) ? .init(element: child, pid: service, kind: .prohibitedApplication) : nil }
        query.process = { .init(pid: $0, parent: 1, seconds: 1, microseconds: 0, executable: "fixture") }
        query.webArea = { _, _, _ in nil }
        XCTAssertTrue(NativeKeyboardIntent.usesWindowCommand(.key, key: "super+s"))

        func needsForeground(_ mapping: WindowGeometry.WindowMapping) throws -> Bool {
            try NativeKeyboardCommandContext.coldService(
                window: panel, mapping: mapping, children: { _ in [child] },
                role: { _ in kAXSheetRole }, query: query)
        }
        XCTAssertTrue(try needsForeground(mapping))

        func unavailable(_ mapping: WindowGeometry.WindowMapping) throws {
            _ = try NativeKeyboardRecipient.resolve(mapping, using: query)
        }
        XCTAssertThrowsError(try unavailable(mapping)) { XCTAssertEqual(($0 as? DriverError)?.code, .inputUnavailable) }
        XCTAssertTrue(try NativeKeyboardUnit.keyboardTransportSupported(
            requireTransport: { mapping }, resolveCurrentRecipient: unavailable, needsForeground: needsForeground))
        XCTAssertFalse(try NativeKeyboardUnit.keyboardTransportSupported(
            requireTransport: { throw DriverError("native transport unavailable", code: .inputUnavailable) },
            resolveCurrentRecipient: unavailable, needsForeground: needsForeground))
        XCTAssertFalse(try NativeKeyboardUnit.keyboardTransportSupported(
            requireTransport: { mapping }, resolveCurrentRecipient: unavailable, needsForeground: { _ in false }))
        XCTAssertThrowsError(try NativeKeyboardUnit.keyboardTransportSupported(
            requireTransport: { mapping }, resolveCurrentRecipient: { _ in throw CancellationError() },
            needsForeground: needsForeground)) { XCTAssertTrue($0 is CancellationError) }
    }

    func testConfirmedLocalPasteRequiresNoForegroundOrSyntheticWindowPreparation() throws {
        // Opaque handles stand for distinct window and editor identities; no GUI is launched.
        let window = AXUIElementCreateApplication(901), editor = AXUIElementCreateApplication(902)
        let unit = NativeKeyboardUnit(application: .current, window: window, element: nil)
        let state = NativeReceiverSnapshot(
            windowRoute: "yes", focus: editor, ancestors: [], foreground: false, window: window,
            focusedWindowRead: .value(window), rawFocus: editor, rawFocusOwner: window,
            rawLocalFocus: true, localReceiverWindowID: 17)
        let readiness = try unit.readiness(kind: .paste, text: "天安门", state: state, includeDelivery: false)
        XCTAssertTrue(readiness.ready, "a confirmed local receiver must be able to receive the paste chord")
    }

    func testLocalKeysRejectKnownSiblingAtResolutionAndAtFinalDispatch() throws {
        let pid: pid_t = 901
        let requested = WindowGeometry.WindowMapping(id: 17, pid: pid, frame: .zero, title: nil, width: 10, height: 10)
        let field = AXUIElementCreateApplication(pid)
        var queries = NativeKeyboardRecipient.Queries()
        queries.focusReport = { _ in .element(field) }
        queries.actualPID = { _ in pid }
        queries.windowID = { _ in 17 }
        queries.belongs = { _, _ in false }
        let recipient = try NativeKeyboardRecipient.resolve(requested, using: queries)
        try recipient.validateFocus(using: queries)
        queries.windowID = { _ in nil }
        try recipient.validateFocus(using: queries)
        queries.windowID = { _ in 18 }
        XCTAssertThrowsError(try NativeKeyboardRecipient.resolve(requested, using: queries)) {
            XCTAssertEqual(($0 as? DriverError)?.code, .inputUnavailable)
        }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries)) {
            XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
        }
        queries.belongs = { _, _ in true } // Attached surface explicitly linked to the same keyboard window.
        try recipient.validateFocus(using: queries)
    }

    func testLocalKeyDownUsesTheReceiverJustValidatedForThisEvent() throws {
        let pid: pid_t = 901
        let mapping = WindowGeometry.WindowMapping(id: 17, pid: pid, frame: .zero, title: nil, width: 10, height: 10)
        let root = AXUIElementCreateApplication(901), original = AXUIElementCreateApplication(902)
        let sibling = AXUIElementCreateApplication(903), ownedEditor = AXUIElementCreateApplication(904)
        var observed = original
        var queries = NativeKeyboardRecipient.Queries()
        queries.focusReport = { _ in .element(observed) }
        queries.actualPID = { _ in pid }
        queries.windowID = { _ in mapping.id }
        queries.fieldWindow = { _ in root }
        queries.focusedWindow = { _ in root }
        let validated = NativeKeyboardRecipient.DispatchFocus()
        func validateReceiver(_ receiver: AXUIElement?) {
            validated.update(.init(windowRoute: "yes", focus: receiver, ancestors: [], foreground: false,
                                   window: root), addressed: nil)
        }
        validateReceiver(original)
        let delivery = NativeKeyboardDelivery.process(try .resolve(mapping, using: queries))
            .followingLocalReceiver(validated)
        let endpoint = try XCTUnwrap(delivery.processRecipient)
        var dispatched = [AXUIElement]()
        func down() throws {
            try endpoint.validateFocus(using: queries)
            dispatched.append(observed)
        }
        try down()
        observed = sibling // Another field of the SAME process and window took focus after the semantic check.
        XCTAssertThrowsError(try down()) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
        observed = ownedEditor
        validateReceiver(ownedEditor) // A proved cell-to-editor handoff on the next scalar.
        try down()
        XCTAssertEqual(dispatched, [original, ownedEditor])

        // A provider can process a focus change during the owning-window query itself.
        queries.windowID = { _ in observed = sibling; return mapping.id }
        XCTAssertThrowsError(try down())
        XCTAssertEqual(dispatched, [original, ownedEditor])

        validateReceiver(nil) // A visual window with no concrete AX receiver keeps its window-addressed transport.
        queries.focusReport = { _ in .absent }
        XCTAssertNoThrow(try endpoint.validateFocus(using: queries))
    }

    func testForegroundPayloadRechecksTheTextClientAfterTheEditorQuery() throws {
        let pid: pid_t = 901
        let window = WindowGeometry.WindowMapping(id: 17, pid: pid, frame: .zero, title: nil, width: 10, height: 10)
        let root = AXUIElementCreateApplication(901), field = AXUIElementCreateApplication(902)
        var queries = NativeKeyboardRecipient.Queries(), front = pid
        queries.focusReport = { _ in .element(field) }
        queries.actualPID = { _ in pid }
        queries.windowID = { _ in window.id }
        queries.foregroundPID = { front }
        var recipient = try NativeKeyboardRecipient.resolve(window, using: queries)
        recipient.expectedLocalFocus = .init(element: field, window: root)
        recipient.requiresForegroundTextClient = true
        XCTAssertNoThrow(try recipient.validateFocus(using: queries))
        recipient.editingHostReady = { false }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries),
                             "a reported ARIA focus can have a different document editing host")
        recipient.editingHostReady = { true }
        XCTAssertNoThrow(try recipient.validateFocus(using: queries))
        queries.focusReport = { _ in front = pid + 1; return .element(field) }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        recipient.requiresForegroundTextClient = false
        XCTAssertNoThrow(try recipient.validateFocus(using: queries), "a layout key has no foreground text-client dependency")
    }

    func testAddressedPasteHonorsTheDocumentCaretAtSelectionAndKeyDown() throws {
        let pid = NSRunningApplication.current.processIdentifier
        let mapping = WindowGeometry.WindowMapping(id: 17, pid: pid, frame: .zero, title: nil, width: 10, height: 10)
        let window = AXUIElementCreateApplication(901), field = AXUIElementCreateApplication(902)
        var unit = NativeKeyboardUnit(application: .current, window: window, element: field)
        unit.originalAddressedElement = true
        var query = NativeKeyboardRecipient.Queries()
        query.focusReport = { _ in .element(field) }
        query.actualPID = { _ in pid }
        query.windowID = { _ in mapping.id }
        var recipient = try NativeKeyboardRecipient.resolve(mapping, using: query)
        recipient.expectedLocalFocus = .init(element: field, window: window)
        var caret: Bool? = false
        func bind(_ kind: NativeKeyboardIntent.Kind, provider: pid_t?) throws {
            try unit.bindPasteSelection(kind: kind, recipient: &recipient,
                chromiumEditorPID: { _ in provider }, ownership: { _ in caret })
        }
        XCTAssertThrowsError(try bind(.paste, provider: pid), "an explicitly conflicting document selection excludes this chord")
        XCTAssertNoThrow(try bind(.key, provider: pid))
        unit.originalAddressedElement = false
        XCTAssertNoThrow(try bind(.paste, provider: pid), "a window paste acts on its current responder")
        unit.originalAddressedElement = true
        XCTAssertNoThrow(try bind(.paste, provider: nil))
        XCTAssertNoThrow(try bind(.paste, provider: pid + 1), "a hosted provider uses its own event route")
        caret = nil
        try bind(.paste, provider: pid)
        XCTAssertNoThrow(try recipient.validateFocus(using: query), "absence of a marker does not exclude paste")
        caret = true
        XCTAssertNoThrow(try recipient.validateFocus(using: query))
        caret = false
        XCTAssertThrowsError(try recipient.validateFocus(using: query), "the marker changed after route selection")
    }

    func testOriginalFocusIsCheckedAfterTheDocumentSelectionQuery() throws {
        let pid: pid_t = 901
        let mapping = WindowGeometry.WindowMapping(id: 17, pid: pid, frame: .zero, title: nil, width: 10, height: 10)
        let window = AXUIElementCreateApplication(901), field = AXUIElementCreateApplication(902)
        let sibling = AXUIElementCreateApplication(903)
        var observed = field
        var query = NativeKeyboardRecipient.Queries()
        query.focusReport = { _ in .element(observed) }
        query.actualPID = { _ in pid }
        query.windowID = { _ in mapping.id }
        var recipient = try NativeKeyboardRecipient.resolve(mapping, using: query)
        recipient.expectedLocalFocus = .init(element: field, window: window)
        recipient.editingHostReady = { observed = sibling; return true }
        XCTAssertThrowsError(try recipient.validateFocus(using: query)) {
            XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
        }
    }

    func testWindowReturnWithOnlyAVisualReceiverDoesNotAcquireAnElementDependency() throws {
        let window = AXUIElementCreateApplication(901), appeared = AXUIElementCreateApplication(902)
        var unit = NativeKeyboardUnit(application: .current, window: window, element: nil)
        unit.windowCommandScope = true
        let before = NativeReceiverSnapshot(windowRoute: "yes", focus: nil, ancestors: [], foreground: false, window: window)
        let continuity = try XCTUnwrap(NativeReceiverContinuity(element: nil, window: window, state: before))
        let current = NativeReceiverSnapshot(windowRoute: "yes", focus: appeared, ancestors: [], foreground: false, window: window)
        let receiver = NativeKeyboardRecipient.DispatchFocus()
        receiver.update(current, addressed: nil, continuity: continuity)
        XCTAssertNil(receiver.expected)
        XCTAssertTrue(try unit.readiness(kind: .key, key: "Return", prepared: true, state: before, includeDelivery: false,
                                         coldListKeyPending: { false }).ready)
        XCTAssertNoThrow(try continuity.validate(current))
    }

    func testFocusWritePreservesFailureBeforeInput() {
        var detail = [String]()
        XCTAssertThrowsError(try NativeReceiverPreparation.setFocus(
            AXUIElementCreateApplication(getpid()), detail: "editor focus", check: {}, onPreparation: { detail.append($0) },
            set: { _, _, _ in .invalidUIElement }))
        XCTAssertEqual(detail, ["editor focus", "editor focus returned AXError -25202"])
    }

    func testHostKeyboardCanRecheckAnAddressedEditorInItsOwnWebRenderer() throws {
        let pid: pid_t = 901
        let window = WindowGeometry.WindowMapping(id: 17, pid: pid, frame: .zero, title: nil, width: 10, height: 10)
        let root = AXUIElementCreateApplication(pid), field = AXUIElementCreateApplication(902)
        let area = AXUIElementCreateApplication(903), sibling = AXUIElementCreateApplication(904)
        var queries = NativeKeyboardRecipient.Queries()
        queries.focusReport = { _ in .absent }
        queries.actualPID = { CFEqual($0, root) ? pid : 905 }
        queries.windowID = { _ in window.id }
        queries.belongs = { node, _ in CFEqual(node, field) }
        queries.webArea = { node, _, owner in CFEqual(node, field) && owner == 905 ? area : nil }
        queries.focusedWindow = { _ in root }
        queries.fieldWindow = { _ in root }
        queries.fieldFocused = { CFEqual($0, field) }
        let validated = NativeKeyboardRecipient.DispatchFocus()
        validated.update(.init(windowRoute: "yes", focus: field, ancestors: [], foreground: true,
                               window: root), addressed: field)
        let delivery = NativeKeyboardDelivery.process(try .resolve(window, using: queries)).followingLocalReceiver(validated)
        let recipient = try XCTUnwrap(delivery.processRecipient)
        try recipient.validateFocus(using: queries)

        queries.focusReport = { _ in .element(sibling) }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.focusReport = { _ in .absent }
        queries.fieldFocused = { _ in false }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.fieldFocused = { CFEqual($0, field) }
        queries.windowID = { CFEqual($0, area) ? 18 : window.id }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.windowID = { _ in window.id }
        queries.webArea = { _, _, _ in nil }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
    }

    func testQualifiedKeyboardRecipientKeepsExactLocalFocusWhenRootReportBecomesAbsent() throws {
        let pid: pid_t = 901
        let window = WindowGeometry.WindowMapping(id: 17, pid: pid, frame: .zero, title: nil, width: 10, height: 10)
        let root = AXUIElementCreateApplication(901), field = AXUIElementCreateApplication(902)
        let sibling = AXUIElementCreateApplication(903)
        var queries = NativeKeyboardRecipient.Queries()
        queries.focusReport = { _ in .element(field) }
        queries.actualPID = { _ in pid }
        queries.windowID = { _ in window.id }
        queries.belongs = { _, _ in false }
        queries.focusedWindow = { _ in root }
        queries.fieldWindow = { _ in root }
        queries.fieldFocused = { CFEqual($0, field) }
        var recipient = try NativeKeyboardRecipient.resolve(window, using: queries)
        recipient.expectedLocalFocus = .init(element: field, window: root)
        try recipient.validateFocus(using: queries)

        queries.focusReport = { _ in .absent }
        try recipient.validateFocus(using: queries)
        queries.windowID = { _ in nil }
        try recipient.validateFocus(using: queries)
        queries.windowID = { _ in window.id }

        queries.focusReport = { _ in .unavailable }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.focusReport = { _ in .element(sibling) }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.focusReport = { _ in .absent }
        queries.fieldFocused = { _ in false }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.fieldFocused = { _ in true }
        queries.fieldWindow = { _ in sibling }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.fieldWindow = { _ in root }
        queries.focusedWindow = { _ in sibling }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.focusedWindow = { _ in root }
        queries.windowID = { _ in window.id + 1 }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.windowID = { _ in window.id }
        queries.actualPID = { _ in pid + 1 }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
    }

    func testQualifiedKeyboardRecipientKeepsOriginalEditorWhenItsPopupReportsTheSelectedItem() throws {
        let pid: pid_t = 901
        let window = WindowGeometry.WindowMapping(id: 17, pid: pid, frame: .zero, title: nil, width: 10, height: 10)
        let root = AXUIElementCreateApplication(901), editor = AXUIElementCreateApplication(902)
        let selectedItem = AXUIElementCreateApplication(903), unrelated = AXUIElementCreateApplication(904)
        let popup = AXUIElementCreateApplication(905)
        var queries = NativeKeyboardRecipient.Queries()
        queries.focusReport = { _ in .element(selectedItem) }
        queries.actualPID = { _ in pid }
        queries.windowID = { _ in window.id }
        queries.belongs = { _, _ in false }
        queries.focusedWindow = { _ in root }
        queries.fieldWindow = { _ in root }
        queries.fieldFocused = { _ in false }
        queries.matchesRelation = { relation, focus, owningWindow, actualPID in
            CFEqual(relation.editor, editor) && CFEqual(relation.related, popup)
                && CFEqual(focus, selectedItem) && CFEqual(owningWindow, root) && actualPID == pid
        }
        var recipient = try NativeKeyboardRecipient.resolve(window, using: queries)
        recipient.expectedLocalFocus = .init(element: editor, window: root, relation: .init(
            editor: editor, related: popup, selection: .virtualFocus(popup: "original-list", via: "owns")))

        let validated = try recipient.validateFocus(using: queries)
        XCTAssertEqual(validated.map { CFEqual($0, editor) }, true)

        queries.focusedWindow = { _ in nil }
        XCTAssertEqual(try recipient.validateFocus(using: queries).map { CFEqual($0, editor) }, true)
        queries.focusedWindow = { _ in root }
        queries.focusReport = { _ in .element(unrelated) }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.focusReport = { _ in .element(selectedItem) }
        queries.actualPID = { CFEqual($0, selectedItem) ? pid + 1 : pid }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.actualPID = { _ in pid }
        queries.focusedWindow = { _ in unrelated }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.focusedWindow = { _ in root }
        queries.focusReport = { _ in .absent }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.focusReport = { _ in .element(selectedItem) }
        recipient.expectedLocalFocus?.relation = nil
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.ownsVirtualFocus = { field, selected, owner, _ in
            CFEqual(field, editor) && CFEqual(selected, selectedItem) && CFEqual(owner, root)
        }
        XCTAssertEqual(try recipient.validateFocus(using: queries).map { CFEqual($0, editor) }, true)
        queries.focusReport = { _ in .element(unrelated) }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.focusReport = { _ in .element(selectedItem) }
        queries.focusedWindow = { _ in unrelated }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        queries.focusedWindow = { _ in root }
        queries.ownsVirtualFocus = { _, selected, _, literalInsertion in
            literalInsertion && CFEqual(selected, selectedItem)
        }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
        recipient.expectedLocalFocus?.literalInsertion = true
        XCTAssertEqual(try recipient.validateFocus(using: queries).map { CFEqual($0, editor) }, true)
        queries.focusReport = { _ in .element(unrelated) }
        XCTAssertThrowsError(try recipient.validateFocus(using: queries))
    }

    func testAutocompleteRequiresVirtualSuggestionAndOriginalDocumentSelection() {
        func accepts(_ completion: String?, _ role: String?, _ focusWritable: Bool?, _ ownsCaret: Bool?) -> Bool {
            NativeReceiverRelation.autocompleteSelection(
                completion: completion, focusedRole: role, focusWritable: focusWritable, selection: { ownsCaret })
        }
        XCTAssertTrue(accepts("list", kAXMenuItemRole, false, true))
        XCTAssertTrue(accepts("both", kAXMenuItemRole, false, true))
        XCTAssertFalse(accepts("list", kAXMenuItemRole, true, true))
        XCTAssertFalse(accepts("list", kAXMenuItemRole, nil, true))
        XCTAssertFalse(accepts("list", kAXMenuItemRole, false, false))
        XCTAssertFalse(accepts("list", kAXMenuItemRole, false, nil))
        XCTAssertFalse(accepts("list", kAXTextFieldRole, false, true))
        XCTAssertFalse(accepts("none", kAXMenuItemRole, false, true))
    }

    func testLiteralContinuationRevalidatesTheOriginalAutocompleteCaret() throws {
        let pid: pid_t = 901
        let window = WindowGeometry.WindowMapping(id: 17, pid: pid, frame: .zero, title: nil, width: 10, height: 10)
        let root = AXUIElementCreateApplication(901), editor = AXUIElementCreateApplication(902)
        let suggestion = AXUIElementCreateApplication(903), other = AXUIElementCreateApplication(904)
        let refreshed = AXUIElementCreateApplication(905)
        var queries = NativeKeyboardRecipient.Queries()
        queries.focusReport = { _ in .element(suggestion) }
        queries.actualPID = { _ in pid }
        queries.windowID = { _ in window.id }
        queries.focusedWindow = { _ in root }
        queries.fieldWindow = { _ in root }
        var recipient = try NativeKeyboardRecipient.resolve(window, using: queries)
        recipient.expectedLocalFocus = .init(element: editor, window: root)
        let dispatch = NativeKeyboardRecipient.DispatchFocus()
        let delivery = NativeKeyboardDelivery.process(recipient)
        let continuation = try XCTUnwrap(
            delivery.followingLocalReceiver(dispatch, allowsAutocomplete: true).processRecipient)
        let ordinary = try XCTUnwrap(delivery.followingLocalReceiver(dispatch).processRecipient)
        queries.matchesAutocompleteCaret = { original, current, scope, actualPID in
            CFEqual(original, editor) && (CFEqual(current, suggestion) || CFEqual(current, refreshed))
                && CFEqual(scope, root) && actualPID == pid
        }

        XCTAssertThrowsError(try continuation.validateFocus(using: queries))
        dispatch.updateAutocomplete(editor: editor, window: root)
        XCTAssertEqual(try continuation.validateFocus(using: queries).map { CFEqual($0, editor) }, true)
        queries.focusReport = { _ in .element(refreshed) }
        XCTAssertEqual(try continuation.validateFocus(using: queries).map { CFEqual($0, editor) }, true)
        XCTAssertThrowsError(try ordinary.validateFocus(using: queries))
        queries.focusReport = { _ in .element(other) }
        XCTAssertThrowsError(try continuation.validateFocus(using: queries))
        queries.focusReport = { _ in .element(suggestion) }
        queries.focusedWindow = { _ in other }
        XCTAssertThrowsError(try continuation.validateFocus(using: queries))
        queries.focusedWindow = { _ in root }
        queries.matchesAutocompleteCaret = { _, _, _, _ in false }
        XCTAssertThrowsError(try continuation.validateFocus(using: queries))
    }

    func testExplicitlyInactiveTextPreparesLocallyButUnknownActivityDoesNotDisqualifyIt() throws {
        let window = AXUIElementCreateApplication(901), editor = AXUIElementCreateApplication(902)
        let unit = NativeKeyboardUnit(application: .current, window: window, element: nil)
        var state = NativeReceiverSnapshot(
            windowRoute: "yes", focus: editor, ancestors: [], foreground: false, window: window,
            localReceiverWindowID: 17, localApplicationActive: false)
        func ready(_ prepared: Bool) throws -> Bool {
            try unit.readiness(kind: .insert, text: "中🙂", prepared: prepared, state: state, includeDelivery: false).ready
        }
        XCTAssertFalse(try ready(false))
        XCTAssertTrue(try ready(true))
        state.localApplicationActive = nil
        XCTAssertTrue(try ready(false))
        let unqualifiedWeb = NativeKeyboardDeliveryProposal(interpreter: .init(kind: .localWeb, area: editor))
        XCTAssertTrue(unqualifiedWeb.processTextUnavailable)
    }

    @MainActor func testScopedPasteSnapshotsClipboardAfterReceiverPreparation() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("initial copy", forType: .string))

        let transaction = try await NativeKeyboardUnit.prepareScopedPasteboard(on: board) {
            await Task.yield()
            board.clearContents()
            XCTAssertTrue(board.setString("copy during preparation", forType: .string))
        }
        try transaction.install("requested paste")
        XCTAssertEqual(board.string(forType: .string), "requested paste")
        let restored = await transaction.finish(.unposted)
        XCTAssertEqual(restored, .restored)
        XCTAssertEqual(board.string(forType: .string), "copy during preparation")
    }

    @MainActor func testScopedPasteStillRejectsCopyAfterSnapshot() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("snapshot", forType: .string))
        let transaction = try await NativeKeyboardUnit.prepareScopedPasteboard(on: board) {}
        board.clearContents()
        XCTAssertTrue(board.setString("later copy", forType: .string))
        let generation = board.changeCount

        XCTAssertThrowsError(try transaction.install("requested paste"))
        let result = await transaction.finish(.unposted)
        XCTAssertEqual(result, .notUsed)
        XCTAssertEqual(board.changeCount, generation)
        XCTAssertEqual(board.string(forType: .string), "later copy")
    }

    @MainActor func testCancelledScopedPasteDoesNotReachClipboardInstall() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("user copy", forType: .string))
        let generation = board.changeCount
        let operation = Task { @MainActor in
            let transaction = try await NativeKeyboardUnit.prepareScopedPasteboard(on: board) {
                withUnsafeCurrentTask { $0?.cancel() }
            }
            try transaction.install("requested paste")
        }

        do {
            try await operation.value
            XCTFail("Expected preparation cancellation")
        } catch is CancellationError {}
        XCTAssertEqual(board.changeCount, generation)
        XCTAssertEqual(board.string(forType: .string), "user copy")
    }

    func testCancellationBeforeInstallDoesNotReportLostClipboardOwnership() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        board.setString("prior", forType: .string)
        let original = board.changeCount
        let transaction = try PasteboardTransaction(board)
        let result = await transaction.finish(.unposted)
        XCTAssertEqual(result, .notUsed)
        XCTAssertEqual(board.changeCount, original)
        XCTAssertEqual(board.string(forType: .string), "prior")
    }

    func testClipboardRestorationPreservesAndChecksPreferredRepresentation() throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        let rich = NSPasteboardItem()
        XCTAssertTrue(rich.setData(Data("<b>Hello</b>".utf8), forType: .html))
        XCTAssertTrue(rich.setData(Data(#"{\rtf1 Hello}"#.utf8), forType: .rtf))
        XCTAssertTrue(board.writeObjects([rich]))
        let original = try XCTUnwrap(board.pasteboardItems?.first)
        let order = original.types
        let textType = NSPasteboard.PasteboardType("public.text")
        XCTAssertEqual(original.availableType(from: [textType]), .html)

        let normal = try PasteboardTransaction(board)
        try normal.install("temporary")
        XCTAssertEqual(normal.restore(), .restored)
        let returned = try XCTUnwrap(board.pasteboardItems?.first)
        XCTAssertEqual(returned.types, order)
        XCTAssertEqual(returned.availableType(from: [textType]), .html)

        let next = try PasteboardTransaction(board)
        try next.install("temporary")
        // Simulate a competing write that retains every byte but prefers RTF.
        let mismatched = next.restore { items in
            let reordered = NSPasteboardItem()
            for type in [.rtf] + order.filter({ $0 != .rtf }) {
                guard let bytes = items[0].data(forType: type), reordered.setData(bytes, forType: type) else {
                    return false
                }
            }
            return board.writeObjects([reordered])
        }
        XCTAssertEqual(mismatched, .ownershipLost)
        XCTAssertEqual(board.pasteboardItems?.first?.availableType(from: [textType]), .rtf)
    }

    func testClipboardOwnershipAgainstSeparateWriterAndSameGenerationChange() throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        for newGeneration in [false, true] {
            board.clearContents()
            XCTAssertTrue(board.setString("user-original", forType: .string))
            let transaction = try PasteboardTransaction(board)
            try transaction.install("暂存🙂")
            let generation = board.changeCount
            if newGeneration {
                // A separate process only touches the test's private named board.
                let peer = Process()
                peer.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
                let js = """
                ObjC.import('AppKit'); function run(a) {
                  const board = $.NSPasteboard.pasteboardWithName(a[0]);
                  board.clearContents;
                  if (!board.setStringForType("new-copy", "public.utf8-plain-text")) throw Error("write failed");
                }
                """
                peer.arguments = ["-l", "JavaScript", "-e", js, board.name.rawValue]
                try peer.run()
                peer.waitUntilExit()
                XCTAssertEqual(peer.terminationStatus, 0)
            } else {
                // An owner can alter a representation without taking a new generation.
                XCTAssertTrue(board.setString("new-copy", forType: .string))
            }
            XCTAssertEqual(board.changeCount != generation, newGeneration)
            XCTAssertThrowsError(try transaction.validateOwnership())
            XCTAssertEqual(transaction.restore(), .ownershipLost)
            XCTAssertEqual(board.string(forType: .string), "new-copy")
        }
    }

    func testSameDriverWriteLeaseSerializesCompleteClipboardLifetimes() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        let path = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: path) }
        board.setString("original", forType: .string)
        let firstLease = try await DesktopLease.acquire(testPath: path.path)
        let first = try PasteboardTransaction(board)
        try first.install("/literal/path.png")
        let second = Task { @MainActor in
            let lease = try await DesktopLease.acquire(testPath: path.path)
            defer { lease.release() }
            XCTAssertEqual(board.string(forType: .string), "original")
            let transaction = try PasteboardTransaction(board)
            try transaction.install("two")
            XCTAssertEqual(board.string(forType: .string), "two")
            XCTAssertEqual(transaction.restore(), .restored)
        }
        try await Task.sleep(for: .milliseconds(50))
        XCTAssertEqual(board.string(forType: .string), "/literal/path.png")
        XCTAssertEqual(first.restore(), .restored)
        firstLease.release()
        try await second.value
        XCTAssertEqual(board.string(forType: .string), "original")
    }

    func testCancelledHandoffStillRestoresAllRepresentationsAndReportsFailedServiceWrite() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        board.clearContents()
        let extra = NSPasteboard.PasteboardType("org.openjiuwen.keyboard-test.binary")
        let item = NSPasteboardItem()
        item.setString("before", forType: .string)
        item.setData(Data([5, 8, 9]), forType: extra)
        XCTAssertTrue(board.writeObjects([item]))
        let beforeDown = try PasteboardTransaction(board)
        try beforeDown.install("cancel before down")
        let immediate = await beforeDown.finish(.unposted)
        XCTAssertEqual(immediate, .restored)
        let afterDown = try PasteboardTransaction(board)
        try afterDown.install("cancel after down")
        let clock = ContinuousClock()
        let start = clock.now
        let task = Task { @MainActor in await afterDown.finish(.scopedChordCompleted) }
        task.cancel()
        let completed = await task.value
        XCTAssertEqual(completed, .restored)
        XCTAssertGreaterThanOrEqual(start.duration(to: clock.now), .milliseconds(490))
        XCTAssertLessThan(start.duration(to: clock.now), .milliseconds(1200))
        XCTAssertEqual(board.string(forType: .string), "before")
        XCTAssertEqual(board.data(forType: extra), Data([5, 8, 9]))
        let failed = try PasteboardTransaction(board)
        try failed.install("temporary")
        XCTAssertEqual(failed.restore(writeItems: { _ in false }), .failed)
    }

    func testCompletedScopedPasteRetainsPayloadForDelayedReader() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("previous clipboard", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("请求文本🙂")
        let read = Task { @MainActor in
            try await Task.sleep(for: .milliseconds(900))
            return board.string(forType: .string)
        }
        let restore = await transaction.finish(.scopedChordCompleted)
        let consumed = try await read.value
        XCTAssertEqual(consumed, "请求文本🙂")
        XCTAssertEqual(restore, .restored)
        XCTAssertEqual(board.string(forType: .string), "previous clipboard")
    }

    func testScopedPasteExtensionStopsAtRequestDeadline() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("before", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("temporary")
        let start = ProcessInfo.processInfo.systemUptime
        let restore = await RequestDiagnostics.$deadline.withValue(start + 0.75) {
            await transaction.finish(.scopedChordCompleted)
        }
        let elapsed = ProcessInfo.processInfo.systemUptime - start
        XCTAssertEqual(restore, .restored)
        XCTAssertGreaterThanOrEqual(elapsed, 0.74)
        XCTAssertLessThan(elapsed, 1.2)
        XCTAssertEqual(board.string(forType: .string), "before")
    }

    func testClipboardTakeoverEndsDeferredHandoffAndPreservesLaterCopy() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("before", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("temporary")
        let writer = Task { @MainActor in
            try await Task.sleep(for: .milliseconds(650))
            board.clearContents()
            XCTAssertTrue(board.setString("newer user copy", forType: .string))
        }
        let clock = ContinuousClock()
        let start = clock.now
        let restore = await transaction.finish(.scopedChordCompleted)
        let elapsed = start.duration(to: clock.now)
        try await writer.value
        XCTAssertEqual(restore, .ownershipLost)
        XCTAssertLessThan(elapsed, .milliseconds(1200))
        XCTAssertEqual(board.string(forType: .string), "newer user copy")
    }

}
