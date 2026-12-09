// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeQtChoiceQualificationTests: XCTestCase {
    func testAnonymousListAndRowUseTheActualPopupAndParentMembership() {
        let popup = ["caption", "list"], rows = ["other-row", "original-row"], cells = ["addressed-choice"]
        XCTAssertTrue(NativeQtComboChoice.containsChoice(element: "addressed-choice", list: "list",
            row: "original-row", popupChildren: popup, listChildren: rows, rowChildren: cells, same: ==))
        XCTAssertFalse(NativeQtComboChoice.containsChoice(element: "sibling-choice", list: "list",
            row: "original-row", popupChildren: popup, listChildren: rows, rowChildren: cells, same: ==))
        XCTAssertFalse(NativeQtComboChoice.containsChoice(element: "addressed-choice", list: "different-list",
            row: "original-row", popupChildren: popup, listChildren: rows, rowChildren: cells, same: ==))
    }

    func testModelRowUsesPopupPointerWhileIndependentFocusableControlKeepsItsAction() {
        func model(_ row: Int, children: [Int]?, focus: AXRead<CFTypeRef>) -> Bool {
            NativeQtComboChoice.isModelCell(row: row, rows: [16, 17], leafChildren: children, focus: focus, same: ==)
        }
        XCTAssertTrue(model(17, children: [], focus: .unavailable(.noValue)))
        XCTAssertFalse(model(17, children: [], focus: .value(kCFBooleanTrue)))
        XCTAssertFalse(model(17, children: [28], focus: .unavailable(.noValue)))
        XCTAssertFalse(model(18, children: [], focus: .unavailable(.noValue)))
        XCTAssertFalse(model(17, children: [], focus: .unsupported))
    }

    func testMixedHostOpenerNeedsItsOwnListInsteadOfItsNameOrApp() {
        func list(_ children: [String]?, parents: [String: String]) -> String? {
            NativeQtPopupOpener.ownedList(opener: "opener", children: children,
                role: { $0 == "native-menu" ? kAXMenuRole : kAXListRole }, parent: { parents[$0] }, same: ==)
        }
        XCTAssertEqual(list(["view"], parents: ["view": "opener"]), "view")
        XCTAssertNil(list(["native-menu"], parents: ["native-menu": "opener"]))
        XCTAssertNil(list(["view"], parents: ["view": "another-opener"]))
        XCTAssertNil(list(["a", "b"], parents: ["a": "opener", "b": "opener"]))
    }

    func testDirectModelChoiceKeepsIndependentActionsAvailable() {
        XCTAssertTrue(NativeDirectListClick.pressableLeaf(actions: [kAXPressAction], hasNoChildren: true))
        XCTAssertFalse(NativeDirectListClick.pressableLeaf(actions: [kAXPressAction], hasNoChildren: false))
        XCTAssertFalse(NativeDirectListClick.pressableLeaf(actions: [kAXPressAction, kAXShowMenuAction], hasNoChildren: true))
        XCTAssertFalse(NativeDirectListClick.pressableLeaf(actions: nil, hasNoChildren: true))
    }

    func testDirectListItemIsSeparateFromCaptionsAndIndependentControls() {
        func item(role: String = kAXStaticTextRole, parentRole: String = kAXListRole,
                  actions: [String]? = [kAXPressAction], listedOnce: Bool = true) -> Bool {
            NativeDirectListClick.directItem(role: role, parentRole: parentRole, actions: actions,
                hasNoChildren: true, listedOnce: listedOnce)
        }
        XCTAssertTrue(item())
        XCTAssertFalse(item(actions: []))
        XCTAssertFalse(item(role: kAXButtonRole))
        XCTAssertFalse(item(parentRole: kAXTableRole))
        XCTAssertFalse(item(listedOnce: false))
    }
}
