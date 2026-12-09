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
