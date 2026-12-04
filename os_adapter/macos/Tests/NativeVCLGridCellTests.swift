// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class NativeVCLGridCellTests: XCTestCase {
    func testNativeTableEditorAndSpreadsheetCellInTheSameProviderProcess() {
        let roles = ["native-row": kAXRowRole, "cell": kAXCellRole, "editor": kAXTextFieldRole,
                     "wrapper": kAXUnknownRole, "nested-table": kAXTableRole, "other-editor": kAXTextFieldRole,
                     "A1": kAXTextFieldRole, "B2": kAXTextFieldRole]
        func owns(_ field: String, rows: [String]?, children: [String: [String]]) -> Bool {
            NativeVCLGridCell.publishesRowEditor(field, rows: rows, role: { roles[$0] }, children: { children[$0] },
                                                 same: ==)
        }
        XCTAssertTrue(owns("editor", rows: ["native-row"], children: ["native-row": ["editor"]]))
        let model = ["native-row": ["cell"], "cell": ["editor"]]
        XCTAssertTrue(owns("editor", rows: ["native-row"], children: model))
        XCTAssertFalse(owns("other-editor", rows: ["native-row"], children: model))
        XCTAssertTrue(owns("editor", rows: ["native-row"], children: ["native-row": ["wrapper"], "wrapper": ["editor"]]))
        XCTAssertFalse(owns("B2", rows: ["native-row"], children: ["native-row": ["nested-table"], "nested-table": ["B2"]]))
        // Aqua VCL publishes spreadsheet cells directly; in smaller tables
        // AXRows contains the cells from column zero. Neither owns a row editor.
        XCTAssertFalse(owns("B2", rows: [], children: ["table": ["A1", "B2"]]))
        XCTAssertFalse(owns("B2", rows: ["A1"], children: ["table": ["A1", "B2"]]))
        XCTAssertFalse(owns("B2", rows: nil, children: [:]))
    }

    func testUnpublishedCellCannotBorrowAnotherTablesSelection() {
        let children = Array(0..<1050)
        var calls = 0
        func contains(_ id: Int) -> Bool? {
            NativeVCLGridCell.containsCell(id, count: children.count, page: { offset, size in
                calls += 1
                return Array(children[offset..<(offset + size)])
            }, same: ==)
        }
        XCTAssertEqual(contains(1), true)
        XCTAssertEqual(calls, 1)
        XCTAssertEqual(contains(1000), true)
        XCTAssertEqual(contains(2000), false)
        XCTAssertNil(NativeVCLGridCell.containsCell(1, count: 2, page: { _, _ in nil }, same: ==))
        XCTAssertEqual(NativeVCLGridCell.containsCell("native editor", count: 1, page: { _, _ in ["AXRow"] }, same: ==), false)
        XCTAssertEqual(NativeVCLGridCell.containsCell("B2", count: 2, page: { _, _ in ["A1", "B2"] }, same: ==), true)
    }

    func testFindingThePublishedEditorDoesNotProbeUnrelatedRows() {
        var reads = [Int]()
        let rows = Array(0..<32)
        XCTAssertTrue(NativeVCLGridCell.publishesRowEditor(80, rows: rows, role: { _ in kAXRowRole },
            children: { row in
                reads.append(row)
                return row == 0 ? [80] : []
            }, same: ==))
        XCTAssertEqual(reads, [0])
    }

    func testCursorTrackingCellCannotDispatchToADifferentPoint() throws {
        let point = CGPoint(x: 511, y: 328)
        XCTAssertThrowsError(try NativeVCLGridCell.requireMousePosition(CGPoint(x: 821, y: 1365), at: point))
        XCTAssertThrowsError(try NativeVCLGridCell.requireMousePosition(nil, at: point))
        XCTAssertNoThrow(try NativeVCLGridCell.requireMousePosition(point, at: point))
    }
}
