// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor
final class NativeKeyboardTitleActivationTests: XCTestCase {
    // Window, title, and button geometry from the signed AppKit probe.
    let window = AXUIElementCreateApplication(801)
    let title = AXUIElementCreateApplication(802)
    let close = AXUIElementCreateApplication(803)
    let other = AXUIElementCreateApplication(804)
    let content = AXUIElementCreateApplication(805)
    let coveringID: CGWindowID = 9010
    let mapping = WindowGeometry.WindowMapping(
        id: 9008, pid: 83100, frame: CGRect(x: 45, y: 885, width: 350, height: 157),
        title: nil, width: 350, height: 157)
    let titleFrame = CGRect(x: 127, y: 893, width: 258, height: 16)

    func testColdTitleNeedsThePointerTransportBeforePreparingApplicationActivity() throws {
        var checkedOwners = [CGWindowID]()
        func validateOwner(_ window: WindowGeometry.WindowMapping) { checkedOwners.append(window.id) }

        XCTAssertFalse(try NativeFocusPipeline.canPrepareColdTitle(
            window: mapping, pointerAvailable: false, validateOwner: validateOwner))
        XCTAssertTrue(checkedOwners.isEmpty)
        XCTAssertTrue(try NativeFocusPipeline.canPrepareColdTitle(
            window: mapping, pointerAvailable: true, validateOwner: validateOwner))
        XCTAssertEqual(checkedOwners, [mapping.id])
    }

    func testWarmSiblingTitleIsAvailableForTheOriginalOrdinaryWindowKey() async throws {
        let shiftRight = try NativeKeyboardIntent(
            unit: "key_sequence", kind: "key", parameters: ["key": "shift+Right"], foreground: false)
        let command = try NativeKeyboardIntent(
            unit: "key_sequence", kind: "key", parameters: ["key": "super+a"], foreground: false)
        func previous(
            _ intent: NativeKeyboardIntent, windowScoped: Bool = true, attached: Bool = false,
            foreground: Bool = false, active: Bool? = true, key: CGWindowID? = 9010
        ) -> CGWindowID? {
            NativeKeyboardTitleActivation.previousKeyWindow(
                intent, windowScoped: windowScoped, attached: attached, foreground: foreground,
                active: active, target: mapping.id, nativeTextTarget: {
                    if intent.kind == .key && key == nil { return false }
                    XCTFail("a proved local key route must not query a native text target")
                    return false
                }, current: { key }, hosted: { nil })?.id
        }
        XCTAssertEqual(previous(shiftRight), coveringID)
        XCTAssertEqual(previous(command), coveringID)
        XCTAssertNil(previous(shiftRight, key: nil))
        XCTAssertNil(previous(shiftRight, key: mapping.id))
        XCTAssertNil(previous(shiftRight, active: false))
        XCTAssertNil(previous(shiftRight, active: nil))
        XCTAssertNil(previous(shiftRight, windowScoped: false))
        XCTAssertNil(previous(shiftRight, attached: true))
        XCTAssertNil(previous(shiftRight, foreground: true))
    }

    func testWarmWindowTextTitleRequiresBothOriginalNativeWindowReceivers() throws {
        let insert = try NativeKeyboardIntent(
            unit: "key_sequence", kind: "insert", parameters: ["text": "中🙂"], foreground: false)
        func previous(
            targetHasNativeEditor: Bool, active: Bool? = true, key: CGWindowID? = 9010,
            windowScoped: Bool = true, attached: Bool = false, foreground: Bool = false
        ) -> CGWindowID? {
            NativeKeyboardTitleActivation.previousKeyWindow(
                insert, windowScoped: windowScoped, attached: attached, foreground: foreground,
                active: active, target: mapping.id, nativeTextTarget: { targetHasNativeEditor }, current: { key },
                hosted: { nil })?.id
        }
        XCTAssertEqual(previous(targetHasNativeEditor: true), coveringID)
        XCTAssertNil(previous(targetHasNativeEditor: false))
        XCTAssertNil(previous(targetHasNativeEditor: true, active: false))
        XCTAssertNil(previous(targetHasNativeEditor: true, active: nil))
        XCTAssertNil(previous(targetHasNativeEditor: true, key: nil))
        XCTAssertNil(previous(targetHasNativeEditor: true, key: mapping.id))
        XCTAssertNil(previous(targetHasNativeEditor: true, windowScoped: false))
        XCTAssertNil(previous(targetHasNativeEditor: true, attached: true))
        XCTAssertNil(previous(targetHasNativeEditor: true, foreground: true))
    }

    func testWarmWindowKeyAndTextCanUseProvedHostedPreviousKeyWhenLocalKeyIsUnavailable() throws {
        let insert = try NativeKeyboardIntent(
            unit: "key_sequence", kind: "insert", parameters: ["text": "中🙂"], foreground: false)
        let key = try NativeKeyboardIntent(
            unit: "key_sequence", kind: "key", parameters: ["key": "shift+Left"], foreground: false)
        let command = try NativeKeyboardIntent(
            unit: "key_sequence", kind: "key", parameters: ["key": "super+a"], foreground: false)
        let previous = WindowGeometry.WindowMapping(
            id: coveringID, pid: mapping.pid, frame: mapping.frame, title: nil, width: mapping.width, height: mapping.height)
        let recipient = NativeKeyboardRecipient(
            pid: mapping.pid, window: coveringID, remoteElement: content, presenter: mapping.pid,
            process: nil, axWindow: nil, remoteRoute: nil, endpoint: nil, endpointProcess: nil)
        let witness = NativeHostedKeyboardFocus(root: other, window: previous, receiver: recipient)
        var hostedReads = 0
        func selection(_ request: NativeKeyboardIntent, local: CGWindowID? = nil, native: Bool = true)
            -> NativeKeyboardTitleActivation.PreviousKey?
        {
            NativeKeyboardTitleActivation.previousKeyWindow(
                request, windowScoped: true, attached: false, foreground: false, active: true,
                target: mapping.id, nativeTextTarget: { native }, current: { local }, hosted: {
                    hostedReads += 1
                    return witness
                })
        }
        XCTAssertEqual(selection(insert, local: coveringID)?.id, coveringID)
        XCTAssertEqual(selection(key, local: coveringID, native: false)?.id, coveringID)
        XCTAssertNil(selection(insert, local: mapping.id))
        XCTAssertNil(selection(insert, native: false))
        XCTAssertNil(selection(key, native: false))
        XCTAssertNil(selection(command))
        XCTAssertEqual(hostedReads, 0)
        for request in [insert, key] {
            guard case .hosted(let selected) = selection(request) else {
                return XCTFail("the native target should use its proved hosted previous key window for \(request.kind)")
            }
            XCTAssertEqual(selected.window.id, coveringID)
        }
        XCTAssertEqual(hostedReads, 2)
    }

    func testWarmPasteRequiresTheOriginalNativeEditorAndPreviousKeyWindow() throws {
        let paste = try NativeKeyboardIntent(
            unit: "clipboard_paste", kind: "paste", parameters: ["text": "文本🙂"], foreground: false)
        let previous = WindowGeometry.WindowMapping(
            id: coveringID, pid: mapping.pid, frame: mapping.frame, title: nil, width: mapping.width, height: mapping.height)
        let recipient = NativeKeyboardRecipient(
            pid: mapping.pid, window: coveringID, remoteElement: content, presenter: mapping.pid,
            process: nil, axWindow: nil, remoteRoute: nil, endpoint: nil, endpointProcess: nil)
        let witness = NativeHostedKeyboardFocus(root: other, window: previous, receiver: recipient)
        func select(
            local: CGWindowID? = nil, hosted: NativeHostedKeyboardFocus? = nil, native: Bool = true,
            windowScoped: Bool = true, addressedElement: Bool = false, attached: Bool = false,
            active: Bool? = true, foreground: Bool = false
        ) -> NativeKeyboardTitleActivation.PreviousKey? {
            NativeKeyboardTitleActivation.previousKeyWindow(
                paste, windowScoped: windowScoped, addressedElement: addressedElement, attached: attached,
                foreground: foreground,
                active: active, target: mapping.id, nativeTextTarget: { native }, current: { local },
                hosted: { hosted })
        }
        XCTAssertEqual(select(local: coveringID)?.id, coveringID)
        guard case .hosted(let selected) = select(hosted: witness) else {
            return XCTFail("window paste should use the proved hosted previous key for its original native editor")
        }
        XCTAssertEqual(selected.window.id, coveringID)
        XCTAssertNil(select())
        XCTAssertNil(select(hosted: witness, native: false))
        XCTAssertNil(select(local: coveringID, native: false))
        XCTAssertNil(select(local: mapping.id, hosted: witness))
        XCTAssertNil(select(hosted: witness, windowScoped: false))
        XCTAssertEqual(select(hosted: witness, windowScoped: false, addressedElement: true)?.id, coveringID)
        XCTAssertNil(select(hosted: witness, native: false, windowScoped: false, addressedElement: true))
        XCTAssertNil(select(hosted: witness, windowScoped: false, addressedElement: true, attached: true))
        XCTAssertNil(select(hosted: witness, attached: true))
        XCTAssertNil(select(hosted: witness, active: false))
        XCTAssertNil(select(hosted: witness, foreground: true))
    }

    func testWarmAddressedOrdinaryInputRequiresTheOriginalNativeEditor() throws {
        let arrow = try NativeKeyboardIntent(
            unit: "key_sequence", kind: "key", parameters: ["key": "shift+Left"], foreground: false)
        let insert = try NativeKeyboardIntent(
            unit: "key_sequence", kind: "insert", parameters: ["text": "X"], foreground: false)
        let focus = try NativeKeyboardIntent(
            unit: "prepare_receiver", kind: "focus", parameters: [:], foreground: false)
        let replace = try NativeKeyboardIntent(
            unit: "key_sequence", kind: "replace", parameters: ["text": "X"], foreground: false)
        let command = try NativeKeyboardIntent(
            unit: "key_sequence", kind: "key", parameters: ["key": "super+a"], foreground: false)
        let previous = WindowGeometry.WindowMapping(
            id: coveringID, pid: mapping.pid, frame: mapping.frame, title: nil, width: mapping.width, height: mapping.height)
        let recipient = NativeKeyboardRecipient(
            pid: mapping.pid, window: coveringID, remoteElement: content, presenter: mapping.pid,
            process: nil, axWindow: nil, remoteRoute: nil, endpoint: nil, endpointProcess: nil)
        let witness = NativeHostedKeyboardFocus(root: other, window: previous, receiver: recipient)
        func select(
            _ request: NativeKeyboardIntent, local: CGWindowID? = nil, native: Bool = true,
            addressedElement: Bool = true, replacement: NativeReplacementUnit.Selection? = nil,
            attached: Bool = false, active: Bool? = true, foreground: Bool = false
        ) -> NativeKeyboardTitleActivation.PreviousKey? {
            NativeKeyboardTitleActivation.previousKeyWindow(
                request, windowScoped: false, addressedElement: addressedElement, replacement: replacement, attached: attached,
                foreground: foreground, active: active, target: mapping.id,
                nativeTextTarget: { native }, current: { local }, hosted: { witness })
        }
        for request in [arrow, insert, focus, command] {
            XCTAssertEqual(select(request)?.id, coveringID)
            XCTAssertEqual(select(request, local: coveringID)?.id, coveringID)
            XCTAssertNil(select(request, native: false))
            XCTAssertNil(select(request, local: coveringID, native: false))
            XCTAssertNil(select(request, addressedElement: false))
            XCTAssertNil(select(request, attached: true))
            XCTAssertNil(select(request, active: false))
            XCTAssertNil(select(request, foreground: true))
        }
        XCTAssertNil(select(replace))
        XCTAssertNil(select(replace, local: coveringID))
        XCTAssertEqual(select(replace, replacement: .range)?.id, coveringID)
        XCTAssertEqual(select(replace, local: coveringID, replacement: .range)?.id, coveringID)
        XCTAssertNil(select(replace, replacement: .shortcut))
        XCTAssertNil(select(replace, native: false, replacement: .range))
        XCTAssertNil(select(replace, addressedElement: false, replacement: .range))
        XCTAssertNil(select(replace, replacement: .range, attached: true))
        XCTAssertNil(select(replace, replacement: .range, active: false))
        XCTAssertNil(select(replace, replacement: .range, foreground: true))
    }

    func testHostedPreviousKeyDiscoversLocalFieldOnlyWhenApplicationFocusIsAbsent() {
        var state = NativeReceiverSnapshot(windowRoute: "no", focus: nil, ancestors: [], foreground: false, window: window)
        var discoveries = 0
        func editor() -> AXUIElement? {
            NativeHostedKeyboardFocus.focusedEditor(state, in: other) {
                discoveries += 1
                return content
            }
        }
        XCTAssertNil(editor(), "an incomplete app focus query does not admit a discovery")
        state.focusReportAbsent = true
        XCTAssertTrue(editor().map({ CFEqual($0, content) }) == true)

        state.rawFocus = content
        state.rawFocusOwner = window
        state.rawLocalFocus = true
        XCTAssertNil(editor(), "a reported sibling does not admit a discovery")
        state.rawFocusOwner = other
        state.rawLocalFocus = false
        XCTAssertNil(editor(), "a reported but unfocused field does not admit a discovery")
        state.rawLocalFocus = true
        XCTAssertTrue(editor().map({ CFEqual($0, content) }) == true)
        XCTAssertEqual(discoveries, 1)
    }

    func testWarmTitleTextTargetRequiresOneProvedLocalTextLeaf() throws {
        let base = sample()
        var query = base
        query.element = { element, attribute in
            if CFEqual(element, self.content), attribute == kAXWindowAttribute { return self.window }
            return base.element(element, attribute)
        }
        query.children = { element in
            if CFEqual(element, self.window) { return [self.content, self.title, self.close] }
            if CFEqual(element, self.content) { return [] }
            return nil
        }
        query.actualPID = { _ in self.mapping.pid }
        query.nativeTextSelection = { CFEqual($0, self.content) }
        func accepts(_ query: NativeKeyboardTitleActivation.Query) throws -> Bool {
            try NativeKeyboardTitleActivation.hasNativeTextTarget(window, pid: mapping.pid, query: query)
        }
        XCTAssertTrue(try accepts(query))
        XCTAssertTrue(try NativeKeyboardTitleActivation.hasNativeTextTarget(
            window, pid: mapping.pid, matching: content, query: query))
        XCTAssertFalse(try NativeKeyboardTitleActivation.hasNativeTextTarget(
            window, pid: mapping.pid, matching: title, query: query))

        var decorated = query
        decorated.children = { node in
            CFEqual(node, self.window) ? [self.content, self.title, self.close, self.other] : []
        }
        XCTAssertTrue(try NativeKeyboardTitleActivation.hasNativeTextTarget(
            window, pid: mapping.pid, matching: content, query: decorated),
            "an explicitly addressed editor owns its text selection independently of sibling decorations")
        decorated.element = { node, key in
            if node == self.window && key == kAXFocusedUIElementAttribute { return self.content }
            return query.element(node, key)
        }
        XCTAssertTrue(try accepts(decorated), "the window's own focused editor identifies its native text receiver")
        var remote = query
        remote.actualPID = { _ in self.mapping.pid + 1 }
        XCTAssertFalse(try accepts(remote))
        remote.actualPID = { _ in nil }
        XCTAssertFalse(try accepts(remote))

        var mixed = query
        mixed.children = { _ in [self.content, self.title, self.close, self.other] }
        XCTAssertFalse(try accepts(mixed))
        mixed.children = { element in CFEqual(element, self.window) ? [self.content, self.title, self.close] : nil }
        XCTAssertFalse(try accepts(mixed))
        mixed.children = { element in CFEqual(element, self.window) ? nil : [] }
        XCTAssertFalse(try accepts(mixed))

        var ambiguous = query
        ambiguous.element = base.element
        XCTAssertFalse(try accepts(ambiguous))
        ambiguous.element = query.element
        ambiguous.nativeTextSelection = { _ in false }
        XCTAssertFalse(try accepts(ambiguous))
    }

    func testWarmTitleRecognizesTheOriginalEditorInItsNativeScrollArea() throws {
        let scroll = AXUIElementCreateApplication(811)
        let verticalBar = AXUIElementCreateApplication(812)
        let base = sample()
        var query = base
        query.string = { element, key in
            if key == kAXRoleAttribute {
                if CFEqual(element, scroll) { return kAXScrollAreaRole }
                if CFEqual(element, verticalBar) { return kAXScrollBarRole }
                if CFEqual(element, self.content) { return kAXTextAreaRole }
            }
            return base.string(element, key)
        }
        query.children = { element in
            if CFEqual(element, self.window) { return [scroll, self.title, self.close] }
            if CFEqual(element, scroll) { return [self.content, verticalBar] }
            if CFEqual(element, self.content) { return [] }
            return nil
        }
        query.scrollContents = { CFEqual($0, scroll) ? [self.content] : nil }
        query.element = { element, key in
            if CFEqual(element, scroll), key == kAXVerticalScrollBarAttribute { return verticalBar }
            if key == kAXWindowAttribute, [scroll, self.content, verticalBar].contains(where: { CFEqual(element, $0) }) {
                return self.window
            }
            if key == kAXParentAttribute {
                if CFEqual(element, scroll) { return self.window }
                if [self.content, verticalBar].contains(where: { CFEqual(element, $0) }) { return scroll }
            }
            return base.element(element, key)
        }
        query.actualPID = { _ in self.mapping.pid }
        query.nativeTextSelection = { CFEqual($0, self.content) }
        func accepts(_ query: NativeKeyboardTitleActivation.Query, matching expected: AXUIElement? = nil) throws -> Bool {
            try NativeKeyboardTitleActivation.hasNativeTextTarget(window, pid: mapping.pid, matching: expected, query: query)
        }
        XCTAssertTrue(try accepts(query))
        XCTAssertTrue(try accepts(query, matching: content))
        XCTAssertFalse(try accepts(query, matching: other))

        // A saved document exposes a document proxy and a title-bar menu
        // alongside the single scroll view. Neither is a competing editor.
        let proxy = AXUIElementCreateApplication(813)
        let menu = AXUIElementCreateApplication(814)
        var document = query
        document.string = { node, key in
            if CFEqual(node, self.window), key == kAXDocumentAttribute { return "file:///tmp/test.txt" }
            if CFEqual(node, menu), key == kAXRoleAttribute { return kAXMenuButtonRole }
            return query.string(node, key)
        }
        document.element = { node, key in
            if CFEqual(node, self.window), key == kAXProxyAttribute { return proxy }
            return query.element(node, key)
        }
        document.children = { node in
            if CFEqual(node, self.window) { return [scroll, self.close, menu, proxy, self.title] }
            return query.children(node)
        }
        XCTAssertTrue(try accepts(document))
        // Once edited, the document menu can expose its separator as a
        // separate title UI element. A second write still owns the same text.
        let separator = AXUIElementCreateApplication(815)
        var edited = document
        edited.children = { node in
            if CFEqual(node, self.window) { return [scroll, self.close, menu, separator, proxy, self.title] }
            return document.children(node)
        }
        edited.element = { node, key in
            if CFEqual(node, menu), key == kAXTitleUIElementAttribute { return separator }
            return document.element(node, key)
        }
        edited.string = { node, key in
            if CFEqual(node, separator), key == kAXRoleAttribute { return kAXStaticTextRole }
            return document.string(node, key)
        }
        XCTAssertTrue(try accepts(edited))
        // The edited-status separator is often a direct window child with
        // no menu relation. Only a passive label on the title row belongs there.
        var unlinked = edited
        unlinked.element = { node, key in
            if CFEqual(node, separator), key == kAXParentAttribute || key == kAXWindowAttribute { return self.window }
            return document.element(node, key)
        }
        unlinked.hint = { _ in
            XCTFail("a passive child needs only local AX bounds, not a window lookup")
            return nil
        }
        unlinked.frame = { node in
            if CFEqual(node, separator) { return CGRect(x: 94, y: 892, width: 14, height: 18) }
            if CFEqual(node, scroll) { return CGRect(x: 45, y: 913, width: 350, height: 129) }
            return CFEqual(node, self.title) ? self.titleFrame : nil
        }
        XCTAssertTrue(try accepts(unlinked))
        var bodyLabel = unlinked
        bodyLabel.frame = { node in
            if CFEqual(node, separator) { return CGRect(x: 94, y: 962, width: 14, height: 18) }
            return unlinked.frame(node)
        }
        XCTAssertFalse(try accepts(bodyLabel))
        let secondMenu = AXUIElementCreateApplication(816)
        var labels = edited
        labels.children = { node in
            if CFEqual(node, self.window) { return [secondMenu, menu, self.title, proxy, separator, scroll, self.close] }
            return edited.children(node)
        }
        labels.string = { node, key in
            if CFEqual(node, secondMenu), key == kAXRoleAttribute { return kAXMenuButtonRole }
            return edited.string(node, key)
        }
        XCTAssertTrue(try accepts(labels))
        var ambiguous = document
        ambiguous.children = { node in
            if CFEqual(node, self.window) { return [scroll, self.close, menu, proxy, self.title, self.other] }
            return query.children(node)
        }
        XCTAssertFalse(try accepts(ambiguous))
        let addressed = try NativeKeyboardTitleActivation.documentEditor(
            window, pid: mapping.pid, matching: content, query: ambiguous)
        XCTAssertTrue(addressed.map { CFEqual($0, content) } == true)
        XCTAssertNil(try NativeKeyboardTitleActivation.documentEditor(
            window, pid: mapping.pid, matching: verticalBar, query: ambiguous))

        // A bounded window enumeration may be unavailable or too large.
        // Direct ancestry still qualifies the bound editor, never a guess.
        var scoped = ambiguous
        scoped.children = { node in
            if CFEqual(node, self.window) { return nil }
            return query.children(node)
        }
        XCTAssertFalse(try accepts(scoped))
        XCTAssertNotNil(try NativeKeyboardTitleActivation.documentEditor(
            window, pid: mapping.pid, matching: content, query: scoped))
        var foreign = ambiguous
        foreign.element = { node, key in
            if CFEqual(node, scroll), key == kAXParentAttribute { return self.other }
            return query.element(node, key)
        }
        XCTAssertNil(try NativeKeyboardTitleActivation.documentEditor(
            window, pid: mapping.pid, matching: content, query: foreign))

        var variant = query
        variant.children = { element in
            CFEqual(element, scroll) ? [self.content, verticalBar, self.other] : query.children(element)
        }
        XCTAssertFalse(try accepts(variant))
        variant = query
        variant.element = { element, key in
            if CFEqual(element, scroll), key == kAXVerticalScrollBarAttribute { return nil }
            return query.element(element, key)
        }
        XCTAssertFalse(try accepts(variant))
        variant = query
        variant.scrollContents = { _ in [self.other] }
        XCTAssertFalse(try accepts(variant))
        variant = query
        variant.element = { element, key in
            if CFEqual(element, self.content), key == kAXParentAttribute { return self.other }
            return query.element(element, key)
        }
        XCTAssertFalse(try accepts(variant))
        variant = query
        variant.actualPID = { CFEqual($0, self.content) ? self.mapping.pid + 1 : self.mapping.pid }
        XCTAssertFalse(try accepts(variant))
    }

    func testBoundScrollEditorInsideNativeSplitPanesKeepsItsOwnIdentity() throws {
        let outer = AXUIElementCreateApplication(811), inner = AXUIElementCreateApplication(812)
        let scroll = AXUIElementCreateApplication(813), sibling = AXUIElementCreateApplication(814)
        var query = sample()
        query.actualPID = { _ in self.mapping.pid }
        query.string = { node, key in
            guard key == kAXRoleAttribute else { return nil }
            if CFEqual(node, scroll) { return kAXScrollAreaRole }
            if CFEqual(node, self.content) { return kAXTextAreaRole }
            if CFEqual(node, inner) || CFEqual(node, outer) { return kAXSplitGroupRole }
            return nil
        }
        query.element = { node, key in
            if key == kAXWindowAttribute { return self.window }
            guard key == kAXParentAttribute else { return nil }
            if CFEqual(node, self.content) { return scroll }
            if CFEqual(node, scroll) { return inner }
            if CFEqual(node, inner) { return outer }
            return CFEqual(node, outer) ? self.window : nil
        }
        query.scrollContents = { CFEqual($0, scroll) ? [self.content] : nil }
        query.children = { node in
            if CFEqual(node, self.content) { return [] }
            if CFEqual(node, scroll) { return [self.content] }
            if CFEqual(node, inner) { return [sibling, scroll] }
            if CFEqual(node, outer) { return [inner] }
            XCTFail("An addressed document does not depend on unrelated panes or a whole window scan.")
            return nil
        }
        func select(_ q: NativeKeyboardTitleActivation.Query) throws -> AXUIElement? {
            try NativeKeyboardTitleActivation.documentEditor(window, pid: mapping.pid, matching: content, query: q)
        }
        XCTAssertTrue(try select(query).map { CFEqual($0, content) } == true)
        var changed = query
        changed.scrollContents = { _ in [sibling] }
        XCTAssertNil(try select(changed))
        changed = query
        changed.element = { node, key in
            if CFEqual(node, inner), key == kAXWindowAttribute { return self.other }
            return query.element(node, key)
        }
        XCTAssertNil(try select(changed))
        changed = query
        changed.actualPID = { self.mapping.pid + (CFEqual($0, outer) ? 1 : 0) }
        XCTAssertNil(try select(changed))
        changed = query
        changed.element = { node, key in
            if CFEqual(node, outer), key == kAXParentAttribute { return inner }
            return query.element(node, key)
        }
        XCTAssertNil(try select(changed))
    }

    func testColdWindowCommandAdmitsAReportedOriginalWindowWithoutAnApplicationFocusObject() {
        XCTAssertTrue(NativeKeyboardTitleActivation.coldCommandCandidate(
            active: false, awaitingTitleActivation: false, localReceiverConfirmed: false,
            reportsOriginalWindowWithoutFocus: true))
        XCTAssertFalse(NativeKeyboardTitleActivation.coldCommandCandidate(
            active: false, awaitingTitleActivation: false, localReceiverConfirmed: false,
            reportsOriginalWindowWithoutFocus: false))
        XCTAssertFalse(NativeKeyboardTitleActivation.coldCommandCandidate(
            active: nil, awaitingTitleActivation: false, localReceiverConfirmed: false,
            reportsOriginalWindowWithoutFocus: true))
        XCTAssertTrue(NativeKeyboardTitleActivation.coldCommandCandidate(
            active: true, awaitingTitleActivation: true, localReceiverConfirmed: true,
            reportsOriginalWindowWithoutFocus: false))
    }

    private func sample() -> NativeKeyboardTitleActivation.Query {
        .init(pid: { _ in self.mapping.pid }, string: { object, key in
            if key == kAXRoleAttribute {
                if CFEqual(object, self.window) { return kAXWindowRole }
                if CFEqual(object, self.title) { return kAXStaticTextRole }
                if CFEqual(object, self.close) { return kAXButtonRole }
            }
            if key == kAXSubroleAttribute {
                if CFEqual(object, self.window) { return kAXStandardWindowSubrole }
                if CFEqual(object, self.close) { return kAXCloseButtonSubrole }
            }
            return nil
        }, element: { object, key in
            if CFEqual(object, self.window) {
                if key == kAXTitleUIElementAttribute { return self.title }
                if key == kAXCloseButtonAttribute { return self.close }
            }
            if CFEqual(object, self.title), key == kAXWindowAttribute || key == kAXParentAttribute { return self.window }
            return nil
        }, proxy: { _ in .unsupported }, hint: { object in
            if CFEqual(object, self.window) { return .init(frame: self.mapping.frame, title: "", id: self.mapping.id) }
            if CFEqual(object, self.title) { return .init(frame: self.titleFrame, title: "") }
            if CFEqual(object, self.close) { return .init(frame: CGRect(x: 53, y: 893, width: 16, height: 16), title: "") }
            return nil
        }, actions: { _ in [] }, hit: { point, pid in
            XCTAssertEqual(pid, self.mapping.pid)
            XCTAssertTrue(self.titleFrame.contains(point))
            return self.title
        })
    }

    private func point(_ sample: NativeKeyboardTitleActivation.Query, covering: CGWindowID? = nil) throws -> CGPoint? {
        try NativeKeyboardTitleActivation.point(element: window, window: mapping, coveringWindow: covering, query: sample)
    }

    private func coveredSample() -> NativeKeyboardTitleActivation.Query {
        let base = sample()
        var query = base
        query.hit = { _, pid in
            XCTAssertEqual(pid, self.mapping.pid)
            return self.other
        }
        query.nativeWindowID = { CFEqual($0, self.other) ? self.coveringID : nil }
        query.currentWindow = { id in .init(id: id, pid: self.mapping.pid, frame: self.mapping.frame) }
        query.children = { root in
            XCTAssertTrue(CFEqual(root, self.window))
            return [self.content, self.close, self.title]
        }
        query.hint = { object in
            if CFEqual(object, self.content) { return .init(frame: CGRect(x: 45, y: 917, width: 350, height: 125), title: "") }
            return base.hint(object)
        }
        return query
    }

    func testKeylessContentPressCanUseOnlyTheBareFrameAboveAlignedWindowButtons() throws {
        let base = sample()
        var query = base
        query.nativeWindowID = { _ in self.mapping.id }
        query.string = { object, key in
            if CFEqual(object, self.other) {
                return key == kAXRoleAttribute ? kAXButtonRole : kAXMinimizeButtonSubrole
            }
            return base.string(object, key)
        }
        query.element = { object, key in
            if key == kAXMinimizeButtonAttribute { return self.other }
            if key == kAXTitleUIElementAttribute { return nil }
            return base.element(object, key)
        }
        query.frame = { object in
            CGRect(x: CFEqual(object, self.close) ? 53 : 73, y: 893, width: 16, height: 16)
        }
        query.hit = { point, _ in point.y > 910 ? self.content : self.window }
        func resolve(_ query: NativeKeyboardTitleActivation.Query, y: CGFloat = 935) throws -> CGPoint? {
            try NativeKeyboardTitleActivation.windowFramePoint(
                element: window, window: mapping, contentPoint: CGPoint(x: 112, y: y), query: query)
        }
        XCTAssertEqual(try resolve(query), CGPoint(x: 220, y: 889))
        XCTAssertNil(try resolve(query, y: 891))
        var undifferentiated = query
        undifferentiated.hit = { _, _ in self.window }
        XCTAssertNil(try resolve(undifferentiated))
        var overlap = query
        overlap.frame = { _ in CGRect(x: 53, y: 893, width: 16, height: 16) }
        XCTAssertNil(try resolve(overlap))
        for obstruction in [content, other, close, nil] {
            var covered = query
            covered.hit = { point, _ in point.y > 910 ? self.content : point.x < 220 ? obstruction : self.window }
            XCTAssertNil(try resolve(covered))
        }
    }

    func testContentClickCanIdentifyASeparatePassiveTitleWithoutStandardButtons() throws {
        let base = sample(), business = CGPoint(x: 200, y: 950)
        var query = base
        query.element = { object, key in key == kAXCloseButtonAttribute ? nil : base.element(object, key) }
        query.children = { _ in [self.content, self.title] }
        query.string = { object, key in
            CFEqual(object, self.content) && key == kAXRoleAttribute ? kAXGroupRole : base.string(object, key)
        }
        let contentFrame = CGRect(x: 45, y: 917, width: 350, height: 125)
        query.hint = { object in
            CFEqual(object, self.content) ? .init(frame: contentFrame, title: "") : base.hint(object)
        }
        query.activationPoint = { _ in CGPoint(x: 55, y: 901) }
        func resolved(_ q: NativeKeyboardTitleActivation.Query) throws -> CGPoint? {
            try NativeKeyboardTitleActivation.point(element: window, window: mapping, contentPoint: business, query: q)
        }
        XCTAssertEqual(try resolved(query), CGPoint(x: titleFrame.midX, y: titleFrame.midY))
        var split = query
        split.children = { _ in [self.title, self.content, self.other] }
        split.hint = { object in
            if CFEqual(object, self.content) { return .init(frame: contentFrame.insetBy(dx: 3, dy: 2), title: "") }
            if CFEqual(object, self.other) { return .init(frame: CGRect(x: 47, y: 918, width: 8, height: 12), title: "") }
            return query.hint(object)
        }
        split.pid = { object in CFEqual(object, self.other) ? self.mapping.pid : query.pid(object) }
        XCTAssertEqual(try resolved(split), CGPoint(x: titleFrame.midX, y: titleFrame.midY))
        XCTAssertNil(try point(query), "A keyboard route has no original content click to qualify this case.")
        var conflict = query
        conflict.activationPoint = { _ in business }
        XCTAssertNil(try resolved(conflict))
        conflict = query
        conflict.hit = { _, _ in self.other }
        XCTAssertNil(try resolved(conflict))
        conflict = query
        conflict.hint = { object in CFEqual(object, self.content) ? .init(frame: self.mapping.frame, title: "") : base.hint(object) }
        XCTAssertNil(try resolved(conflict), "The content overlaps the proposed title press.")
        conflict = query
        conflict.children = { _ in [self.content, self.title, self.other] }
        XCTAssertNil(try resolved(conflict))
    }

    func testCoveredTitleUsesOnlyKnownSiblingAndOriginalWindowChildren() async throws {
        let query = coveredSample()
        XCTAssertEqual(try point(query, covering: coveringID), CGPoint(x: 256, y: 901))
        XCTAssertNil(try point(query))
        XCTAssertNil(try point(query, covering: mapping.id))
        XCTAssertNil(try point(query, covering: coveringID + 1))
        var ownerLink = query
        let sibling = AXUIElementCreateApplication(807)
        ownerLink.nativeWindowID = { CFEqual($0, sibling) ? self.coveringID : nil }
        ownerLink.string = { object, key in
            CFEqual(object, sibling) && key == kAXRoleAttribute ? kAXWindowRole : query.string(object, key)
        }
        ownerLink.element = { object, key in
            CFEqual(object, self.other) && key == kAXWindowAttribute ? sibling : query.element(object, key)
        }
        XCTAssertEqual(try point(ownerLink, covering: coveringID), CGPoint(x: 256, y: 901))
        ownerLink.nativeWindowID = { CFEqual($0, sibling) ? self.coveringID : self.mapping.id }
        XCTAssertNil(try point(ownerLink, covering: coveringID))
        var direct = sample()
        direct.nativeWindowID = { _ in XCTFail("direct hit looked up covering window"); return nil }
        direct.currentWindow = { _ in XCTFail("direct hit looked up native row"); return nil }
        direct.children = { _ in XCTFail("direct hit searched window children"); return nil }
        XCTAssertEqual(try point(direct, covering: coveringID), CGPoint(x: 256, y: 901))
    }

    func testCoveredTitleRequiresLiveHitAndNativeRowOfTheSpecifiedSibling() async throws {
        let base = coveredSample()
        var query = base
        query.hit = { _, _ in nil }
        XCTAssertNil(try point(query, covering: coveringID))
        query = base
        query.pid = { CFEqual($0, self.other) ? self.mapping.pid + 1 : base.pid($0) }
        XCTAssertNil(try point(query, covering: coveringID))
        query = base
        query.hit = { _, _ in self.close }
        query.nativeWindowID = { _ in self.mapping.id }
        XCTAssertNil(try point(query, covering: coveringID))
        query = base
        let missed = mapping.frame.offsetBy(dx: mapping.frame.width, dy: 0)
        for row: NativeInputWindowHit.PublicWindow? in [
            nil, .init(id: coveringID + 1, pid: mapping.pid, frame: mapping.frame),
            .init(id: coveringID, pid: mapping.pid + 1, frame: mapping.frame),
            .init(id: coveringID, pid: mapping.pid, frame: missed),
        ] {
            query.currentWindow = { _ in row }
            XCTAssertNil(try point(query, covering: coveringID))
        }
    }

    func testCoveredTitleRequiresCompleteUniqueTitleAndUnobstructedSiblingGeometry() async throws {
        let base = coveredSample()
        var query = base
        for children: [AXUIElement]? in [nil, [content, close], [title, content, title]] {
            query.children = { _ in children }
            XCTAssertNil(try point(query, covering: coveringID))
        }
        query = base
        for frame: CGRect? in [nil, .zero, titleFrame] {
            query.hint = { object in
                CFEqual(object, self.content) ? .init(frame: frame, title: "") : base.hint(object)
            }
            XCTAssertNil(try point(query, covering: coveringID))
        }
        // Another standard button supplies a valid title row, but the centre
        // is also covered by this direct button of the addressed window.
        let zoom = AXUIElementCreateApplication(806)
        query = base
        query.children = { _ in [self.close, self.title, zoom] }
        query.string = { object, key in
            CFEqual(object, zoom) && key == kAXRoleAttribute ? kAXButtonRole : base.string(object, key)
        }
        query.hint = { object in
            CFEqual(object, zoom) ? .init(frame: self.titleFrame, title: "") : base.hint(object)
        }
        XCTAssertNil(try point(query, covering: coveringID))
    }

    func testExactPassiveTitleInTheStandardWindowButtonRow() async throws {
        let query = sample()
        XCTAssertEqual(try point(query), CGPoint(x: 256, y: 901))
        for missing in [kAXParentAttribute, kAXWindowAttribute] {
            var partial = query
            partial.element = { object, key in key == missing ? nil : query.element(object, key) }
            XCTAssertEqual(try point(partial), CGPoint(x: 256, y: 901))
        }
    }

    func testPassiveTitlePressKeepsItsAddressAndSignedScreenPointOnOtherDisplays() async throws {
        let base = sample()
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        for offset in [CGPoint(x: -1400, y: 0), CGPoint(x: 0, y: -1200), .zero] {
            let frame = mapping.frame.offsetBy(dx: offset.x, dy: offset.y)
            let target = WindowGeometry.WindowMapping(id: mapping.id, pid: mapping.pid, frame: frame,
                title: nil, width: mapping.width, height: mapping.height)
            var query = base
            query.hint = { element in
                guard let hint = base.hint(element), let bounds = hint.frame else { return nil }
                return .init(frame: bounds.offsetBy(dx: offset.x, dy: offset.y), title: hint.title, id: hint.id)
            }
            query.hit = { point, pid in base.hit(CGPoint(x: point.x - offset.x, y: point.y - offset.y), pid) }
            let point = try XCTUnwrap(NativeKeyboardTitleActivation.point(element: window, window: target,
                                                                         query: query))
            XCTAssertEqual(point, CGPoint(x: titleFrame.midX + offset.x, y: titleFrame.midY + offset.y))
            let press = try NativeFocusPipeline.passiveTitlePress(at: point, window: target, source: source)
            var events = [CGEventType]()
            try await press.deliver(check: { _, _ in }, post: { event, screenPoint in
                XCTAssertEqual(screenPoint, point)
                BackgroundEvents.addressPointerEvent(event, window: target, point: screenPoint)
                XCTAssertEqual(event.location, point)
                XCTAssertEqual(event.getIntegerValueField(.eventTargetUnixProcessID), Int64(target.pid))
                XCTAssertEqual(event.getIntegerValueField(CGEventField(rawValue: 51)!), Int64(target.id))
                events.append(event.type)
            }, canRelease: { true }, skipped: { XCTFail("missing title release") }, onDispatch: {}, onPosted: {})
            XCTAssertEqual(events, [.leftMouseDown, .leftMouseUp])
        }
    }

    func testTitleMustBeTheActualHitInTheRetainedStandardWindow() async throws {
        let base = sample()
        var query = base
        query.hit = { _, _ in self.other }
        XCTAssertNil(try point(query))
        query.hit = { _, _ in self.window }
        XCTAssertNil(try point(query))
        query = base
        query.pid = { _ in self.mapping.pid + 1 }
        XCTAssertNil(try point(query))
        query = base
        query.hint = { object in
            CFEqual(object, self.window) ? .init(frame: self.mapping.frame, title: "", id: self.mapping.id + 1) : base.hint(object)
        }
        XCTAssertNil(try point(query))
        query = base
        query.string = { object, key in
            CFEqual(object, self.window) && key == kAXSubroleAttribute ? kAXDialogSubrole : base.string(object, key)
        }
        XCTAssertNil(try point(query))
    }

    func testInteractiveProxyContentAndToolbarTitlesDoNotQualify() async throws {
        let base = sample()
        for actions: [String]? in [[kAXPressAction], nil] {
            var query = base
            query.actions = { _ in actions }
            XCTAssertNil(try point(query))
        }
        for relation in [kAXParentAttribute, kAXWindowAttribute] {
            var query = base
            query.element = { object, key in
                if key == relation { return self.other }
                return base.element(object, key)
            }
            XCTAssertNil(try point(query))
        }
        var content = base
        content.hint = { object in
            CFEqual(object, self.title) ? .init(frame: self.titleFrame.offsetBy(dx: 0, dy: 70), title: "") : base.hint(object)
        }
        XCTAssertNil(try point(content))
        var noButtonRow = base
        noButtonRow.element = { object, key in key == kAXCloseButtonAttribute ? nil : base.element(object, key) }
        XCTAssertNil(try point(noButtonRow))

        var proxy = base
        proxy.proxy = { _ in .unavailable(.cannotComplete) }
        XCTAssertNil(try point(proxy))
        proxy.proxy = { _ in .unavailable(.noValue) }
        XCTAssertEqual(try point(proxy), CGPoint(x: 256, y: 901))
        proxy.proxy = { _ in .value(self.title) }
        XCTAssertNil(try point(proxy))
        proxy.proxy = { _ in .value(self.other) }
        proxy.hint = { object in
            CFEqual(object, self.other) ? .init(frame: self.titleFrame, title: "") : base.hint(object)
        }
        XCTAssertNil(try point(proxy))
        proxy.hint = { object in
            CFEqual(object, self.other) ? .init(frame: CGRect(x: 117, y: 893, width: 8, height: 16), title: "") : base.hint(object)
        }
        XCTAssertEqual(try point(proxy), CGPoint(x: 256, y: 901))
    }
}
