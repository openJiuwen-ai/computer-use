// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import XCTest
@testable import ComputerUseDriver

final class NativeCellEditorHandoffTests: XCTestCase {
    func testNewEditorFollowsItsOriginalCellWhenTheWindowMovesAfterTheFirstCharacter() throws {
        typealias Node = NativeCellEditorEvidence.Node<String>
        let cellFrame = CGRect(x: 463, y: 317, width: 167, height: 19)
        var cell = Node(id: "B2", pid: 8, role: "AXTextField", window: "window", parent: "table", focused: true,
                        frame: cellFrame, children: [])
        let table = Node(id: "table", pid: 8, role: "AXTable", window: "window", parent: "region", focused: true)
        var region = Node(id: "region", pid: 8, role: "AXGroup", window: "window", children: ["table"], selected: [])
        let anchor = try XCTUnwrap(NativeCellEditorEvidence.capture(
            owner: cell, table: table, region: region, window: "window", pid: 8,
            windowOrigin: CGPoint(x: 256, y: 139), same: ==))
        let newOrigin = CGPoint(x: 366, y: 79)
        cell.frame = cellFrame.offsetBy(dx: 110, dy: -60)
        region.children = ["table", "inline root"]
        region.selected = ["inline root"]
        let root = Node(id: "inline root", pid: 8, role: "AXGroup", window: "window", parent: "region",
                        frame: CGRect(x: 574, y: 257, width: 164, height: 18),
                        children: ["active editor"], selected: ["active editor"])
        var editor = Node(id: "active editor", pid: 8, role: "AXTextArea", window: "window", parent: root.id,
                          focused: true, frame: CGRect(x: 574, y: 257, width: 12, height: 18))
        func prove(_ windowOrigin: CGPoint?) -> Bool {
            NativeCellEditorEvidence.prove(anchor, owner: cell, table: table, region: region, root: root,
                                           editor: editor, windowOrigin: windowOrigin, same: ==) != nil
        }
        XCTAssertTrue(prove(newOrigin))
        XCTAssertFalse(prove(nil))
        XCTAssertFalse(prove(CGPoint(x: 256, y: 139)), "a cell moving by itself cannot claim the original editor")
        editor.frame = editor.frame?.offsetBy(dx: 167, dy: 0)
        XCTAssertFalse(prove(newOrigin), "the neighbor's editor must not receive the suffix")
        editor.frame = root.frame
        region.selected = ["another editing root"]
        XCTAssertFalse(prove(newOrigin))
    }
}
