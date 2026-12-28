// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class NativeForegroundAttachmentTests: XCTestCase {
    private func exposure(
        role: String = "AXPopover", hit: UInt32? = 20, receiver: String? = "button",
        surfaceID: UInt32? = 20, controlID: UInt32? = 10, owned: Bool = true,
        path: [String] = ["document", "attached", "group"], children: [String]? = ["button"],
        keyboardWindow: String? = nil
    ) throws -> NativeGlobalClickTarget.Exposure {
        let attachment = NativeForegroundAttachment(
            document: 10, physicalID: 20, surface: "attached", element: "button", ancestors: path)
        let facts = NativePopupFacts<String, Int>(
            role: { ["attached": role, "group": "AXGroup", "button": "AXButton",
                     "title": "AXStaticText", "nested": "AXButton"][$0] },
            subrole: { _ in nil }, modal: { _ in role == "AXSheet" },
            parent: { ["title": "button", "nested": "button", "button": "group", "group": "attached"][$0] },
            children: { $0 == "attached" ? ["group"] : children },
            windowID: { $0 == "attached" ? surfaceID : controlID }, process: { 1 })
        if let keyboardWindow {
            return try attachment.keyboardExposure(focused: keyboardWindow, id: hit, facts: facts, same: ==)
        }
        return try attachment.exposure(windowHit: hit, pointHit: receiver, facts: facts, same: ==, owned: { _ in owned })
    }

    func testPopoverAndModalSheetUseTheirOwnPhysicalWindowForControlsBoundToADocument() throws {
        XCTAssertEqual(try exposure(), .target)
        XCTAssertEqual(try exposure(role: "AXSheet", path: ["attached", "group"]), .target)
        XCTAssertEqual(try exposure(receiver: "title", controlID: 20), .target)
    }

    func testAnotherReceiverOrAReplacedControlDoesNotInheritTheAttachment() throws {
        XCTAssertNotEqual(try exposure(hit: nil), .target)
        XCTAssertNotEqual(try exposure(hit: 10), .target)
        XCTAssertNotEqual(try exposure(hit: 30), .target)
        XCTAssertNotEqual(try exposure(owned: false), .target)
        XCTAssertNotEqual(try exposure(receiver: nil), .target)
        XCTAssertNotEqual(try exposure(receiver: "nested"), .target)
        XCTAssertNotEqual(try exposure(receiver: "other"), .target)
        XCTAssertNotEqual(try exposure(role: "AXWindow"), .target)
        XCTAssertNotEqual(try exposure(controlID: 30), .target)
        XCTAssertNotEqual(try exposure(surfaceID: 30), .target)
        XCTAssertNotEqual(try exposure(surfaceID: nil), .target)
        XCTAssertNotEqual(try exposure(path: ["document", "group"]), .target)
        XCTAssertNotEqual(try exposure(children: ["other"]), .target)
        XCTAssertNotEqual(try exposure(children: nil), .target)
    }

    func testKeyboardFollowsTheRetainedSheetAndNeverFallsThroughToItsDocument() throws {
        XCTAssertEqual(try exposure(role: "AXSheet", receiver: nil, controlID: 20,
            path: ["attached", "group"], keyboardWindow: "attached"), .target)
        XCTAssertNotEqual(try exposure(role: "AXSheet", keyboardWindow: "anotherSheet"), .target)
        XCTAssertNotEqual(try exposure(role: "AXSheet", hit: 10, keyboardWindow: "document"), .target)
        XCTAssertNotEqual(try exposure(role: "AXSheet", hit: 30, keyboardWindow: "attached"), .target)
        XCTAssertNotEqual(try exposure(role: "AXSheet", children: ["other"], keyboardWindow: "attached"), .target)
    }

    private func menuExposure(
        surface: String = "popover", hit: UInt32? = 30, receiver: String? = "item",
        nativePopup: Bool = true, itemRole: String = "AXMenuItem", itemID: UInt32 = 20,
        parent: String = "menu", publishedMenu: String = "menu", children: [String]? = ["item"]
    ) throws -> NativeGlobalClickTarget.Exposure {
        let control = NativeForegroundAttachment(
            document: 10, physicalID: 30, surface: surface, element: "item",
            ancestors: [surface, "opener", "menu"])
        let owner: UInt32 = surface == "popover" ? 20 : 10
        let facts = NativePopupFacts<String, Int>(
            role: { ["document": "AXWindow", "popover": "AXPopover", "opener": "AXPopUpButton",
                     "menu": "AXMenu", "item": itemRole, "title": "AXStaticText"][$0] },
            subrole: { _ in nil }, modal: { _ in nil },
            parent: { ["item": parent, "menu": "opener", "opener": surface, "title": "item"][$0] },
            children: { $0 == surface ? ["opener"] : $0 == "opener" ? [publishedMenu] : children },
            windowID: { $0 == "item" ? itemID : owner }, process: { 1 },
            nativePopup: { nativePopup && $0 == 30 })
        return try control.exposure(windowHit: hit, pointHit: receiver, facts: facts, same: ==, owned: { _ in true })
    }

    func testMenuTrackingWindowCanDifferFromBothTheDocumentAndThePresentingPopover() throws {
        XCTAssertEqual(try menuExposure(), .target)
        XCTAssertEqual(try menuExposure(surface: "document", itemID: 10), .target)
    }

    func testTrackingWindowRequiresTheOriginalMenuItemAndExactPopupHit() throws {
        XCTAssertNotEqual(try menuExposure(hit: 31), .target)
        XCTAssertNotEqual(try menuExposure(hit: 20), .target)
        XCTAssertNotEqual(try menuExposure(nativePopup: false), .target)
        XCTAssertNotEqual(try menuExposure(receiver: nil), .target)
        XCTAssertNotEqual(try menuExposure(receiver: "title"), .target)
        XCTAssertNotEqual(try menuExposure(receiver: "other"), .target)
        XCTAssertNotEqual(try menuExposure(itemRole: "AXButton"), .target)
        XCTAssertNotEqual(try menuExposure(itemID: 40), .target)
        XCTAssertNotEqual(try menuExposure(parent: "other"), .target)
        XCTAssertNotEqual(try menuExposure(publishedMenu: "other"), .target)
        XCTAssertNotEqual(try menuExposure(children: ["other"]), .target)
        XCTAssertNotEqual(try menuExposure(children: nil), .target)
    }
}
