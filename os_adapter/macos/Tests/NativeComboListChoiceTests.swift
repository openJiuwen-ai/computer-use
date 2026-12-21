// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeComboListChoiceTests: XCTestCase {
    private func fixture() -> NativeComboListChoice {
        .init(row: AXUIElementCreateApplication(101), list: AXUIElementCreateApplication(102),
              scroll: AXUIElementCreateApplication(103), combo: AXUIElementCreateApplication(104),
              document: AXUIElementCreateApplication(105), popup: 42)
    }

    func testExpandedChoiceKeepsDocumentScopeAndAddressesItsScrollWindow() throws {
        let choice = fixture()
        var unit = NativeElementPointerUnit(application: .current, window: choice.document, element: choice.row)
        unit.singleLeftClick = true
        let mapping = WindowGeometry.WindowMapping(id: 42, pid: 22, frame: CGRect(x: 75, y: 300, width: 201, height: 90),
                                                    title: nil, width: 201, height: 90)
        let ordinary = unit.pointerUnit(mapping: mapping)
        XCTAssertTrue(CFEqual(try XCTUnwrap(ordinary.nativeWindow), choice.document))
        unit.comboList = choice
        let pointer = unit.pointerUnit(mapping: mapping)
        XCTAssertTrue(CFEqual(unit.window, choice.document))
        XCTAssertTrue(CFEqual(try XCTUnwrap(pointer.nativeWindow), choice.scroll))
        XCTAssertTrue(CFEqual(unit.element, choice.row))
        XCTAssertEqual(pointer.window.id, choice.popup)
    }

    func testLivePopupCanBeIdentifiedFromItsScrollAreaIfTheRowNumberIsMissing() {
        let choice = fixture()
        var unit = NativeElementPointerUnit(application: .current, window: choice.document, element: choice.row)
        unit.singleLeftClick = true
        for surface: CGWindowID? in [42, 41, nil] {
            let actual = NativeComboListChoice.query(
                unit, ancestors: [choice.document, choice.combo, choice.scroll, choice.list],
                role: { node in
                    if CFEqual(node, choice.list) { return kAXListRole }
                    if CFEqual(node, choice.scroll) { return kAXScrollAreaRole }
                    return kAXComboBoxRole
                }, windowID: { node in
                    if CFEqual(node, choice.document) { return 41 }
                    if CFEqual(node, choice.row) { return nil }
                    return surface
                })
            XCTAssertEqual(actual, surface == 42 ? choice : nil)
        }
    }

    func testAnItemFromADifferentPopupCannotInheritTheSelectedAddress() {
        func valid(owner: CGWindowID? = 41, row: CGWindowID? = 42, list: CGWindowID? = 42,
                   scroll: CGWindowID? = 42, expanded: Bool? = true) -> Bool {
            NativeComboListChoice.accepts(expected: 42, document: owner, row: row, list: list, scroll: scroll,
                                          expanded: expanded)
        }
        XCTAssertTrue(valid())
        XCTAssertTrue(valid(list: nil, expanded: nil))
        XCTAssertTrue(valid(row: nil))
        XCTAssertTrue(valid(scroll: nil))
        XCTAssertFalse(valid(row: 41))
        XCTAssertFalse(valid(scroll: 43))
        XCTAssertFalse(valid(list: 43))
        XCTAssertFalse(valid(owner: 42))
        XCTAssertFalse(valid(expanded: false))
        XCTAssertFalse(valid(row: 43, list: 43, scroll: 43))
    }

    func testCoveredListRequiresOneLiveRowUnderThePoint() {
        let frame = CGRect(x: 30, y: 30, width: 220, height: 18)
        func owns(_ keys: [Int]?, sibling: CGRect? = nil) -> Bool {
            NativeComboListChoice.ownsPoint(CGPoint(x: 50, y: 40), selected: 3, frame: frame, children: keys,
                                            same: ==, bounds: { _ in sibling })
        }
        XCTAssertTrue(owns([3]))
        XCTAssertTrue(owns([1, 3], sibling: frame.offsetBy(dx: 0, dy: -18)))
        XCTAssertFalse(owns(nil))
        XCTAssertFalse(owns([3, 3]))
        XCTAssertFalse(owns([1]))
        XCTAssertFalse(owns([1, 3]))
        XCTAssertFalse(owns([1, 3], sibling: frame))
    }

    func testScrollPreparationUsesTheSameWindowAsTheChoice() throws {
        let choice = fixture()
        var unit = NativeElementPointerUnit(application: .current, window: choice.document, element: choice.row)
        unit.singleLeftClick = true
        unit.comboList = choice
        let bounds = CGRect(x: 75, y: 300, width: 201, height: 90)
        let mapping = WindowGeometry.WindowMapping(id: 42, pid: 22, frame: bounds, title: nil, width: 201, height: 90)
        let region = AXUIElementCreateApplication(ProcessInfo.processInfo.processIdentifier)
        let exposure = NativeElementViewport.Exposure(mapping: mapping, region: region, viewport: bounds,
            frame: bounds.offsetBy(dx: 0, dy: 300), direction: "down", pages: 2, distance: 180)
        let preparation = unit.exposurePointerUnit(exposure)
        XCTAssertTrue(CFEqual(try XCTUnwrap(preparation.nativeWindow), choice.scroll))
        XCTAssertEqual(preparation.window.id, choice.popup)
    }

    func testOnlyVisibleRowsNeedCheckingInALongPopup() throws {
        var requests = [String]()
        let result = NativeComboListChoice.rows(at: 191, same: ==) { key -> [Int]? in
            requests.append(key)
            return key == kAXVisibleChildrenAttribute ? [189, 190, 191] : nil
        }
        XCTAssertEqual(result, [189, 190, 191])
        XCTAssertEqual(requests, [kAXVisibleChildrenAttribute])
    }

    func testSparseVisibleRowsKeepTheCompleteListFallback() {
        for sparse: [Int]? in [nil, [], [10, 11]] {
            let result = NativeComboListChoice.rows(at: 12, same: ==) { key in
                key == kAXVisibleChildrenAttribute ? sparse : [10, 11, 12]
            }
            XCTAssertEqual(result, [10, 11, 12])
        }
        let repeated = NativeComboListChoice.rows(at: 12, same: ==) { key in
            key == kAXVisibleChildrenAttribute ? [12, 12] : [10, 11, 12]
        }
        XCTAssertEqual(repeated, [12, 12])
    }

    func testDistantPopupChoiceUsesItsLivePixelDistanceWithoutExpandingGenericSteps() throws {
        let viewport = CGRect(x: 3, y: 70, width: 200, height: 95)
        for offset in [3648.0, -3648, 140] {
            let frame = CGRect(x: 3, y: viewport.midY + offset - 9, width: 200, height: 18)
            let ordinary = try XCTUnwrap(NativeElementViewport.movement(frame: frame, viewport: viewport))
            let choice = try XCTUnwrap(NativeElementViewport.movement(
                frame: frame, viewport: viewport, pixelScroll: true))
            XCTAssertEqual(choice.direction, offset > 0 ? "down" : "up")
            XCTAssertEqual(ordinary.pages * viewport.height, min(3 * viewport.height, abs(offset)), accuracy: 0.1)
            XCTAssertEqual(choice.pages * viewport.height, abs(offset), accuracy: 0.1)
        }
    }

    func testTheInnerListAndItsClipShareTheSameNativePixelGrid() throws {
        let choice = fixture()
        let viewport = CGRect(x: 100, y: 100, width: 240, height: 100)
        let frame = CGRect(x: 100, y: 2403, width: 210, height: 20)
        for region in [choice.list, choice.scroll, choice.document] {
            let step = try XCTUnwrap(NativeElementViewport.movement(
                frame: frame, viewport: viewport, pixelScroll: choice.scrollsByPixel(region)))
            let pixels = step.pages * viewport.height
            XCTAssertEqual(pixels, CFEqual(region, choice.document) ? 300 : 2263, accuracy: 0.01)
        }
    }
}
