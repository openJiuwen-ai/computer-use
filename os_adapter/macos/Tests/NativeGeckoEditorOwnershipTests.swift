// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeGeckoEditorOwnershipTests: XCTestCase {
    private let advertised = ["AXMozDebugDescriptionForTextMarker", "AXMozDebugDescriptionForTextMarkerRange"]

    @MainActor func testUnicodeInsertionUsesTheSameGeckoWidgetOnlyForItsOwnLiveSelectionAndWindow() throws {
        let window = AXUIElementCreateApplication(1201), editor = AXUIElementCreateApplication(1202)
        let document = AXUIElementCreateApplication(1203), neighbor = AXUIElementCreateApplication(1204)
        var unit = NativeKeyboardUnit(application: .current, window: window, element: editor)
        unit.originalAddressedElement = true
        unit.geckoInsertion = .init(element: editor, document: document, window: window, pid: unit.application.processIdentifier)
        unit.keyboardInsertion = .init(role: kAXTextFieldRole, subrole: nil)
        let selection = NativeTextSelection(count: 3, location: 1, length: 1)
        var state = NativeReceiverSnapshot(windowRoute: "yes", focus: editor, ancestors: [], foreground: false,
            window: window, surface: window, scopeRoute: "yes", rawFocus: editor, rawFocusOwner: window,
            rawLocalFocus: true, localReceiverWindowID: 8)
        func observe() throws -> NativeKeyboardDeliveryProposal {
            try XCTUnwrap(unit.textProposal(kind: .insert, text: "网🧪", state: state,
                textEditor: { _ in true }, layoutPlan: { _ in nil }, read: { _, _, _, _ in
                    .init(interpreter: .init(kind: .localWeb, area: document, complete: true))
                }))
        }
        XCTAssertTrue(try observe().processTextUnavailable, "A marker provider alone does not own the document's live insertion point")
        unit.insertionSelection = selection
        let matched = try observe()
        XCTAssertFalse(matched.processTextUnavailable)
        XCTAssertTrue(matched.qualifiedLocalEditor.map { CFEqual($0, editor) } == true)
        XCTAssertFalse(matched.requiresForegroundTextClient)
        state.rawFocus = neighbor
        XCTAssertTrue(try observe().processTextUnavailable, "A projected editor cannot borrow its neighbor's first responder")
        state.rawFocus = editor
        state.localReceiverWindowID = nil
        XCTAssertTrue(try observe().processTextUnavailable, "A remote or unresolved window cannot borrow Gecko's local input context")
    }

    @MainActor func testNamesAtBothEndsDoNotQualifyAnUnownedOrUnresolvedEditorRange() {
        for owner in ["neighbor", ""] {
            XCTAssertFalse(NativeGeckoTextProvider.provesEditor(
                "requested", in: "document", parameters: { _ in self.advertised },
                ownsRange: { editor, _ in editor == owner }))
        }
    }

    @MainActor func testOriginalGeckoEditorCanBeBoundWithoutDebugAttributesOnTheEditor() {
        var checks = [String]()
        XCTAssertTrue(NativeGeckoTextProvider.provesEditor(
            "requested", in: "document", parameters: { $0 == "document" ? self.advertised : [] },
            ownsRange: { editor, document in
                checks.append("\(editor) in \(document)")
                return true
            }))
        XCTAssertEqual(checks, ["requested in document"])
    }

    @MainActor func testAnUnrelatedWebDocumentKeepsItsOwnEditingRoute() {
        XCTAssertFalse(NativeGeckoTextProvider.provesEditor(
            "requested", in: "embeddedWebKit", parameters: { $0 == "requested" ? self.advertised : [] },
            ownsRange: { _, _ in XCTFail("An unrelated document does not need a Gecko range probe"); return true }))
    }

    @MainActor func testAdjacentTextAndNestedEditorsDoNotOwnTheOriginalRange() {
        let roles = ["leaf": "AXStaticText", "wrapper": "AXGroup", "label": "AXStaticText",
                     "neighbor": "AXTextField", "nestedLeaf": "AXStaticText", "doc": "AXWebArea"]
        let parents = ["leaf": "wrapper", "wrapper": "field", "label": "doc", "nestedLeaf": "neighbor",
                       "neighbor": "field", "doc": "field"]
        func owns(_ name: String) -> Bool {
            NativeGeckoTextProvider.containsMarkerOwner(
                name, element: "field", same: ==, role: { roles[$0] }, parent: { parents[$0] })
        }
        XCTAssertTrue(owns("field"))
        XCTAssertTrue(owns("leaf"))
        XCTAssertFalse(owns("label"))
        XCTAssertFalse(owns("nestedLeaf"))
    }
}
