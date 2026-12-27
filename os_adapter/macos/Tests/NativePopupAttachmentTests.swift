// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class NativePopupAttachmentTests: XCTestCase {
    private func facts(
        children: [String]?, ownerSubrole: String = "AXStandardWindow", ownerModal: Bool = false,
        leafRole: String = "AXStaticText", leafWindow: UInt32 = 20,
        popupSubrole: String = "AXDialog", nativePopup: Bool = false
    ) -> NativePopupFacts<String, Int> {
        .init(
            role: { ["popup": "AXWindow", "list": "AXList", "leaf": leafRole, "owner": "AXWindow"][$0] },
            subrole: { $0 == "owner" ? ownerSubrole : popupSubrole }, modal: { $0 == "owner" && ownerModal },
            parent: { ["leaf": "list", "list": "owner"][$0] },
            children: { $0 == "popup" ? children : $0 == "list" ? ["leaf"] : [] },
            windowID: { ["popup": 10, "list": 20, "leaf": leafWindow, "owner": 20][$0] }, process: { 51 },
            nativePopup: { $0 == 10 && nativePopup })
    }

    private var foregroundChoice: NativeForegroundListChoice<String, Int> {
        // AXWindow is absent on the leaf. The observed document and the
        // physical dialog publish the same list through different paths.
        NativeForegroundListChoice(
            process: 51, owner: "owner", ownerID: 20, ancestors: ["owner", "opener", "list"],
            element: "leaf", popup: "popup", popupID: 10)
    }

    private func foregroundFacts(
        process: Int = 51, memberWindow: UInt32 = 10, popupChildren: [String]? = ["list"],
        openerChildren: [String] = ["list"], listChildren: [String] = ["leaf", "visible"],
        visibleParent: String = "list", modal: Bool = false
    ) -> NativePopupFacts<String, Int> {
        NativePopupFacts<String, Int>(
            role: { ["owner": "AXWindow", "opener": "AXMenuButton", "popup": "AXWindow",
                     "list": "AXList", "leaf": "AXStaticText", "visible": "AXStaticText"][$0] },
            subrole: { $0 == "owner" ? "AXStandardWindow" : "AXDialog" },
            modal: { $0 == "popup" && modal },
            parent: { ["leaf": "list", "visible": visibleParent, "list": memberWindow == 10 ? "popup" : "opener",
                       "opener": "owner"][$0] },
            children: { node in
                if node == "popup" { return popupChildren }
                return ["owner": ["opener"], "opener": openerChildren, "list": listChildren][node]
            },
            windowID: { ["popup": 10, "list": memberWindow, "leaf": memberWindow,
                         "visible": memberWindow, "owner": 20][$0] },
            process: { process })
    }

    private func foregroundExposure(
        hit: UInt32? = 10, pointHit: String? = "leaf", process: Int = 51, memberWindow: UInt32 = 10,
        popupChildren: [String]? = ["list"], openerChildren: [String] = ["list"],
        listChildren: [String] = ["leaf"], modal: Bool = false
    ) throws -> NativeGlobalClickTarget.Exposure {
        let facts = foregroundFacts(process: process, memberWindow: memberWindow, popupChildren: popupChildren,
            openerChildren: openerChildren, listChildren: listChildren, modal: modal)
        return try foregroundChoice.exposure(windowHit: hit, pointHit: pointHit, facts: facts, same: ==)
    }

    func testForegroundScrollWhenLeafReportsPhysicalWindowButReadCameFromOpener() throws {
        let facts = foregroundFacts()
        let path = ["owner", "opener", "list"]
        let owner = try NativeForegroundListChoice<String, Int>.observedOwner(
            window: "popup", id: 10, ancestors: path, facts: facts, same: ==)
        XCTAssertEqual(owner.window, "owner")
        XCTAssertEqual(owner.id, 20)
        let choice = NativeForegroundListChoice(
            process: 51, owner: owner.window, ownerID: owner.id, ancestors: path,
            element: "leaf", popup: "popup", popupID: 10)
        XCTAssertTrue(try choice.permitsScroll(windowHit: 10, pointHit: "visible", facts: facts, same: ==))
        XCTAssertEqual(try choice.exposure(windowHit: 10, pointHit: "leaf", facts: facts, same: ==), .target)
        XCTAssertFalse(try choice.permitsScroll(
            windowHit: 10, pointHit: "visible", facts: foregroundFacts(openerChildren: []), same: ==))
    }

    func testForegroundScrollInsideDocumentRequiresItsOwnRetainedList() throws {
        let choice = NativeForegroundListChoice(
            process: 51, owner: "owner", ownerID: 20, ancestors: ["owner", "opener", "list"],
            element: "leaf", popup: "owner", popupID: 20)
        let facts = foregroundFacts(memberWindow: 20)
        XCTAssertTrue(try choice.permitsScroll(windowHit: 20, pointHit: "visible", facts: facts, same: ==))
        XCTAssertEqual(try choice.exposure(windowHit: 20, pointHit: "leaf", facts: facts, same: ==), .target)
        XCTAssertFalse(try choice.permitsScroll(windowHit: 20, pointHit: "opener", facts: facts, same: ==))
        let changed = foregroundFacts(memberWindow: 20, listChildren: ["visible"])
        XCTAssertEqual(try choice.exposure(windowHit: 20, pointHit: "leaf", facts: changed, same: ==), .otherControl)
    }

    func testForegroundScrollCanUseAVisibleSiblingButClickStillRequiresTheTarget() throws {
        for memberWindow: UInt32 in [10, 20] {
            let facts = foregroundFacts(memberWindow: memberWindow)
            for hit in ["list", "visible"] {
                XCTAssertTrue(try foregroundChoice.permitsScroll(windowHit: 10, pointHit: hit, facts: facts, same: ==))
                XCTAssertEqual(try foregroundChoice.exposure(windowHit: 10, pointHit: hit, facts: facts, same: ==),
                    .otherControl)
            }
        }
    }

    func testForegroundScrollRequiresBothPathsAndTheOriginalPhysicalReceiver() throws {
        func permits(_ hit: String?, window: UInt32? = 10, facts: NativePopupFacts<String, Int>? = nil) throws -> Bool {
            try foregroundChoice.permitsScroll(
                windowHit: window, pointHit: hit, facts: facts ?? foregroundFacts(), same: ==)
        }
        XCTAssertFalse(try permits("visible", window: 20))
        XCTAssertFalse(try permits("list", window: 11))
        XCTAssertFalse(try permits("list", window: nil))
        XCTAssertFalse(try permits(nil))
        XCTAssertFalse(try permits("opener"))
        XCTAssertFalse(try permits("visible", facts: foregroundFacts(listChildren: ["leaf"])))
        XCTAssertFalse(try permits("visible", facts: foregroundFacts(visibleParent: "other list")))
        XCTAssertFalse(try permits("list", facts: foregroundFacts(listChildren: ["replacement", "visible"])))
        XCTAssertFalse(try permits("list", facts: foregroundFacts(openerChildren: ["other list"])))
        XCTAssertFalse(try permits("list", facts: foregroundFacts(popupChildren: ["other list"])))
    }

    func testForegroundChoiceIsExposedThroughItsPhysicalPopup() throws {
        XCTAssertEqual(try foregroundExposure(), .target)
        XCTAssertEqual(try foregroundExposure(memberWindow: 20), .target)
    }

    func testForegroundChoiceRejectsAnotherReceiverOrDetachedPathBeforePress() throws {
        XCTAssertEqual(try foregroundExposure(hit: 11), .otherWindow(11))
        XCTAssertEqual(try foregroundExposure(hit: 20), .otherWindow(20))
        XCTAssertEqual(try foregroundExposure(hit: nil), .unresolved)
        XCTAssertEqual(try foregroundExposure(pointHit: "other leaf"), .otherControl)
        XCTAssertEqual(try foregroundExposure(pointHit: nil), .otherControl)
        XCTAssertEqual(try foregroundExposure(process: 52), .otherControl)
        XCTAssertEqual(try foregroundExposure(memberWindow: 11), .otherControl)
        XCTAssertEqual(try foregroundExposure(popupChildren: ["other list"]), .otherControl)
        XCTAssertEqual(try foregroundExposure(popupChildren: ["list", "list"]), .otherControl)
        XCTAssertEqual(try foregroundExposure(openerChildren: ["other list"]), .otherControl)
        XCTAssertEqual(try foregroundExposure(listChildren: ["other leaf"]), .otherControl)
        XCTAssertEqual(try foregroundExposure(modal: true), .otherControl)
    }

    func testRetainsListIdentityWhenAnUnrelatedPopupChildAppears() throws {
        let sole = facts(children: ["list"])
        let stamp = try XCTUnwrap(NativePopupAttachment.observe(popup: "popup", list: "list", facts: sole, same: ==))
        for siblings in [["caption", "list"], ["list", "second list"]] {
            let current = facts(children: siblings)
            XCTAssertNotNil(try NativePopupAttachment.observe(popup: "popup", list: "list", facts: current, same: ==))
            XCTAssertTrue(try NativePopupAttachment.confirms(stamp, leaf: "leaf", ancestors: ["popup", "list"],
                popup: "popup", currentOwner: "owner", facts: current, same: ==))
            XCTAssertTrue(NativeQtComboChoice.containsChoice(element: "leaf", list: "list", row: nil,
                popupChildren: siblings, listChildren: ["leaf"], rowChildren: nil, same: ==))
        }
        for missing in [nil, [], ["different list"], ["list", "list"]] as [[String]?] {
            let current = facts(children: missing)
            XCTAssertNil(try NativePopupAttachment.observe(popup: "popup", list: "list", facts: current, same: ==))
            XCTAssertFalse(try NativePopupAttachment.confirms(stamp, leaf: "leaf", ancestors: ["popup", "list"],
                popup: "popup", currentOwner: "owner", facts: current, same: ==))
            XCTAssertFalse(NativeQtComboChoice.containsChoice(element: "leaf", list: "list", row: nil,
                popupChildren: missing, listChildren: ["leaf"], rowChildren: nil, same: ==))
        }
    }

    func testDirectMemberInNonmodalOwnerDialogHasIndependentPhysicalAndLogicalIdentities() throws {
        let observed = facts(children: ["list"], ownerSubrole: "AXDialog", leafRole: "AXButton")
        let stamp = try XCTUnwrap(NativePopupAttachment.observe(popup: "popup", list: "list", facts: observed, same: ==))
        XCTAssertTrue(try NativePopupAttachment.confirms(stamp, leaf: "leaf", ancestors: ["popup", "list"],
            popup: "popup", currentOwner: "owner", facts: observed, same: ==))
        XCTAssertFalse(try NativePopupAttachment.confirms(stamp, leaf: "leaf", ancestors: ["popup", "list"],
            popup: "popup", currentOwner: "owner", facts: facts(children: ["list"], leafWindow: 21), same: ==))
        XCTAssertFalse(try NativePopupAttachment.confirms(stamp, leaf: "leaf", ancestors: ["popup", "list"],
            popup: "popup", currentOwner: "owner", facts: facts(children: ["list"], ownerModal: true), same: ==))
    }

    func testNativePopupLevelQualifiesAnUnknownSubroleWithTheExactForwardList() throws {
        let observed = facts(children: ["list"], popupSubrole: "AXUnknown", nativePopup: true)
        let stamp = try XCTUnwrap(NativePopupAttachment.observe(popup: "popup", list: "list", facts: observed, same: ==))
        XCTAssertTrue(try NativePopupAttachment.confirms(stamp, leaf: "leaf", ancestors: ["popup", "list"],
            popup: "popup", currentOwner: "owner", facts: observed, same: ==))
        let disappeared = facts(children: ["list"], popupSubrole: "AXUnknown")
        XCTAssertFalse(try NativePopupAttachment.confirms(stamp, leaf: "leaf", ancestors: ["popup", "list"],
            popup: "popup", currentOwner: "owner", facts: disappeared, same: ==))
        for other in [
            facts(children: ["other"], popupSubrole: "AXUnknown", nativePopup: true),
            facts(children: ["list"], popupSubrole: "AXStandardWindow", nativePopup: true),
        ] {
            XCTAssertNil(try NativePopupAttachment.observe(popup: "popup", list: "list", facts: other, same: ==))
        }
    }
}
