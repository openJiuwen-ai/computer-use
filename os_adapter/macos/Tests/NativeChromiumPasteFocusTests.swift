// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeChromiumPasteFocusTests: XCTestCase {
    func testSharedPasteCanRefineOnlyAnInertProjectionInTheSameDocumentAndWindow() {
        func resolve(
            role: String = kAXGroupRole, focused: Bool? = false, editable: Bool? = false,
            writable: Bool? = false, actions: [String]? = [], currentInWindow: Bool = true,
            currentDocument: String? = "document", selectedEditor: String? = "field"
        ) -> String? {
            NativeReceiverContinuity.sharedPasteEditor(
                retained: "projection", current: "field", retainedRole: role, retainedFocused: focused,
                retainedEditable: editable, retainedValueWritable: writable, retainedActions: actions,
                belongs: { $0 == "projection" || currentInWindow },
                document: { $0 == "projection" ? "document" : currentDocument },
                ownsCaret: { _ in selectedEditor == "field" })
        }
        XCTAssertEqual(resolve(), "field")
        XCTAssertNil(resolve(selectedEditor: "sibling"), "sharing cannot bind another editor merely because it lives in the same document")
        XCTAssertNil(resolve(selectedEditor: nil))
        XCTAssertNil(resolve(role: kAXTextFieldRole))
        XCTAssertNil(resolve(focused: true))
        XCTAssertNil(resolve(editable: true))
        XCTAssertNil(resolve(writable: nil))
        XCTAssertNil(resolve(actions: [kAXPressAction]))
        XCTAssertNil(resolve(currentInWindow: false))
        XCTAssertNil(resolve(currentDocument: "sibling"))
        XCTAssertNil(resolve(currentDocument: nil))
    }

    func testSelectionMustPointToTheSameEditorAtBothEnds() {
        let doc = AXUIElementCreateApplication(7000)
        let editor = AXUIElementCreateApplication(7001), adjacent = AXUIElementCreateApplication(7002)
        var first: UInt8 = 1, last: UInt8 = 2
        let start = AXTextMarkerCreate(kCFAllocatorDefault, &first, 1)
        let end = AXTextMarkerCreate(kCFAllocatorDefault, &last, 1)
        let range = AXTextMarkerRangeCreate(kCFAllocatorDefault, start, end)
        var endOwner: AXUIElement? = adjacent
        let query = NativeDocumentLocation.Query(attribute: { node, name in
            node == doc && name == "AXSelectedTextMarkerRange" ? range : nil
        }, markerOwner: { node, marker in
            guard node == doc else { return nil }
            return CFEqual(marker, start) ? editor : endOwner
        }, clock: { 0 })
        XCTAssertNil(NativeChromiumPasteFocus.selectionOwner(in: doc, query: query))
        endOwner = nil
        XCTAssertNil(NativeChromiumPasteFocus.selectionOwner(in: doc, query: query))
        endOwner = editor
        XCTAssertEqual(NativeChromiumPasteFocus.selectionOwner(in: doc, query: query), editor)
    }

    func testWindowSearchCompletesEveryPageBeforeChoosingTheFocusedField() {
        let fields = (0..<71).map { AXUIElementCreateApplication(pid_t(9000 + $0)) }
        func search(_ candidates: [AXUIElement], focused: [AXUIElement]) -> AXUIElement? {
            NativeChromiumPasteFocus.uniqueFocusedField(pageSize: 64, withinBudget: { true }, page: { cursor, size in
                let start = cursor.flatMap { candidates.firstIndex(of: $0) }.map { $0 + 1 } ?? 0
                return Array(candidates.dropFirst(start).prefix(size))
            }, focused: { focused.contains($0) })
        }
        XCTAssertEqual(search(fields, focused: [fields[70]]), fields[70])
        XCTAssertEqual(search(Array(fields.prefix(64)), focused: [fields[63]]), fields[63])
        XCTAssertNil(search(fields, focused: [fields[0], fields[70]]))
        XCTAssertNil(search(fields, focused: []))
    }

    func testUnfinishedWindowSearchDoesNotBindAPartialMatch() {
        let editor = AXUIElementCreateApplication(9000)
        var available = true
        let partial = NativeChromiumPasteFocus.uniqueFocusedField(pageSize: 1, withinBudget: { available },
            page: { _, _ in [editor] }, focused: { _ in available = false; return true })
        XCTAssertNil(partial)
        let repeated = NativeChromiumPasteFocus.uniqueFocusedField(pageSize: 1, withinBudget: { true },
            page: { _, _ in [editor] }, focused: { _ in true })
        XCTAssertNil(repeated)
    }

    func testPasteFocusRequiresTheOriginalNativeResponderEvenWhenTheWindowIsReady() {
        let editor = AXUIElementCreateApplication(1001), sibling = AXUIElementCreateApplication(1002)
        var state = NativeReceiverSnapshot(windowRoute: "yes", focus: nil, ancestors: [], foreground: false)
        state.focusReportAbsent = true
        XCTAssertTrue(state.receives(nil))
        XCTAssertFalse(state.receivesPreparedPasteEditor(editor))
        state = NativeReceiverSnapshot(windowRoute: "yes", focus: editor, ancestors: [], foreground: false)
        XCTAssertFalse(state.receivesPreparedPasteEditor(editor))
        state.localReceiverWindowID = 17
        XCTAssertTrue(state.receivesPreparedPasteEditor(editor))
        state = NativeReceiverSnapshot(windowRoute: "yes", focus: sibling, ancestors: [],
                                       foreground: false, localReceiverWindowID: 17)
        XCTAssertFalse(state.receivesPreparedPasteEditor(editor))
    }

    func testRestoredPasteReconnectsOnceAndPreservesThePreviousSelection() async throws {
        let editor = AXUIElementCreateApplication(1001)
        var state = NativeReceiverSnapshot(windowRoute: "yes", focus: nil, ancestors: [], foreground: false)
        var range = CFRange(location: 2, length: 3)
        var presses = 0, restorations = 0
        let access = NativePointerFocusUnit.PreparationAccess(
            ready: { state.receivesPreparedPasteEditor(editor) }, selection: { range },
            preparePointer: {}, clickPointer: {
                presses += 1
                state = NativeReceiverSnapshot(windowRoute: "yes", focus: editor, ancestors: [],
                                               foreground: false, localReceiverWindowID: 17)
                range = CFRange(location: 4, length: 0)
            }, receives: { state.receivesPreparedPasteEditor(editor) }, selectionWritable: { true },
            restoreSelection: { original in
                range = original
                restorations += 1
                return .success
            })
        try await NativePointerFocusUnit.prepare(intent: .paste, access: access, check: {}, wait: {})
        XCTAssertEqual(presses, 1)
        XCTAssertEqual(restorations, 1)
        XCTAssertEqual(range.location, 2)
        XCTAssertEqual(range.length, 3)
        try await NativePointerFocusUnit.prepare(intent: .paste, access: access, check: {}, wait: {})
        XCTAssertEqual(presses, 1)
        XCTAssertEqual(restorations, 1)
    }
}
