// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeRowClickReceiverTests: XCTestCase {
    func testColdRowOwnsPassiveCaptionsButNotIndependentControlsOrOtherDocuments() {
        let text = AXUIElementCreateApplication(101), cell = AXUIElementCreateApplication(102)
        let row = AXUIElementCreateApplication(103), table = AXUIElementCreateApplication(104)
        let window = AXUIElementCreateApplication(105), sibling = AXUIElementCreateApplication(106)
        var actionOwner: AXUIElement?
        func resolve(role: String, owningWindow: AXUIElement, pid: pid_t = 1) -> AXUIElement? {
            NativeRowClickReceiver.row(for: text, in: window, pid: 1, role: { node in
                if CFEqual(node, text) { return role }
                if CFEqual(node, cell) { return kAXCellRole }
                if CFEqual(node, row) { return kAXRowRole }
                return kAXTableRole
            }, parent: { node in
                if CFEqual(node, text) { return cell }
                if CFEqual(node, cell) { return row }
                return table
            }, selected: { _ in false }, owner: { _ in owningWindow }, process: { _ in pid },
               ownsPress: { part in actionOwner.map { CFEqual(part, $0) } == true })
        }
        XCTAssertTrue(resolve(role: kAXStaticTextRole, owningWindow: window).map { CFEqual($0, row) } == true)
        for role in [kAXButtonRole, kAXCheckBoxRole, kAXTextFieldRole] {
            XCTAssertNil(resolve(role: role, owningWindow: window))
        }
        XCTAssertNil(resolve(role: kAXStaticTextRole, owningWindow: sibling))
        XCTAssertNil(resolve(role: kAXStaticTextRole, owningWindow: window, pid: 2))
        for part in [text, cell] {
            actionOwner = part
            XCTAssertNil(resolve(role: kAXStaticTextRole, owningWindow: window))
        }
    }
}
