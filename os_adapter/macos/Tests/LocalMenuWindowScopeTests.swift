// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class LocalMenuWindowScopeTests: XCTestCase {
    func testFinalAddressedActionCannotOverrideKnownDifferentPhysicalWindow() {
        let roles = ["doc": "AXWindow", "menu": "AXMenu", "item": "AXMenuItem"]
        let edges = ["doc": ["menu"], "menu": ["item"]]
        func validate(actual: String?, action: Bool) throws {
            try NativeInputMembershipBoundary.validate(leaf: "item", ancestors: ["doc", "menu"], window: "doc",
                currentWindow: actual, attachedMenuAction: action, same: ==, role: { roles[$0] },
                children: { edges[$0] ?? [] })
        }
        XCTAssertThrowsError(try validate(actual: "sibling", action: true))
        XCTAssertNoThrow(try validate(actual: "doc", action: true))
        XCTAssertNoThrow(try validate(actual: nil, action: true))
        XCTAssertThrowsError(try validate(actual: nil, action: false))
    }

    func testCrossWindowChoiceUsesActualOwnerOrSamePublishedList() {
        let original = AXUIElementCreateApplication(1101), popup = AXUIElementCreateApplication(1102)
        let opener = AXUIElementCreateApplication(1103), choices = AXUIElementCreateApplication(1104)
        let leaf = AXUIElementCreateApplication(1105), sibling = AXUIElementCreateApplication(1106)
        let captions = AXUIElementCreateApplication(1107)
        let owner = NativeApplicationReader.Window(ref: "doc", title: "", element: original)
        var candidate = NativeApplicationReader.Window(ref: "popup", title: "", element: popup, modal: false)
        let roles = [original: kAXWindowRole, popup: kAXWindowRole, opener: kAXComboBoxRole,
                     choices: kAXListRole, leaf: kAXStaticTextRole]
        var edges = [original: [opener], opener: [choices], choices: [leaf], popup: [sibling]]
        func qualifies() -> Bool {
            NativeScopeResolver.confirmsMenuWindow(popup: candidate, owner: owner, leaf: leaf,
                ancestors: [original, opener, choices], role: { roles[$0] }, children: { edges[$0] ?? [] })
        }
        candidate.parent = "doc"
        XCTAssertTrue(qualifies(), "a confirmed child window can present the original control")
        edges[opener] = [sibling]
        XCTAssertFalse(qualifies(), "a known parent cannot restore a departed choice")
        edges[opener] = [choices]
        candidate.parent = nil
        edges[popup] = [captions, choices]
        XCTAssertTrue(qualifies(), "both windows publish the exact same currently attached list")
        edges[popup] = [sibling]
        XCTAssertFalse(qualifies(), "a different window with similar contents cannot receive input")
        edges[popup] = [choices, choices]
        XCTAssertFalse(qualifies(), "ambiguous presentation")
        edges[popup] = [choices]
        candidate.parent = "other"
        XCTAssertFalse(qualifies(), "a conflicting physical parent wins over the shared object")
        candidate.parent = nil
        candidate.contentHost = "other"
        XCTAssertFalse(qualifies(), "a known other logical host wins over a shared object")
        candidate.contentHost = nil
        candidate.parentUnknown = true
        XCTAssertFalse(qualifies(), "conflicting parent evidence")
    }
}
