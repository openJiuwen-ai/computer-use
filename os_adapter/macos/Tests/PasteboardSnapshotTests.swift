// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class PasteboardSnapshotTests: XCTestCase {
    func testUnavailableItemListCannotAuthorizeClearingEvenWithoutAdvertisedTypes() throws {
        for types: [NSPasteboard.PasteboardType]? in [nil, [], [.string]] {
            XCTAssertThrowsError(try PasteboardTransaction.readableItems(nil, types: types)) { error in
                XCTAssertEqual((error as? DriverError)?.code, .inputUnavailable)
            }
        }
        XCTAssertThrowsError(try PasteboardTransaction.readableItems([], types: [.string]))
        let item = NSPasteboardItem()
        XCTAssertTrue(item.setString("visible", forType: .string))
        XCTAssertEqual(try PasteboardTransaction.readableItems([item], types: nil), [item])
    }

    func testAnUnavailableRepresentationDiffersFromAReadableZeroByteValue() throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        let extra = NSPasteboard.PasteboardType("org.openjiuwen.test.attachment")
        board.declareTypes([.string, extra], owner: nil)
        XCTAssertTrue(board.setString("old", forType: .string))
        let original = board.changeCount
        XCTAssertNil(board.pasteboardItems?.first?.data(forType: extra))
        XCTAssertThrowsError(try PasteboardTransaction(board)) { error in
            XCTAssertEqual((error as? NativeRouteUnavailable)?.code, .inputUnavailable)
        }
        XCTAssertEqual(board.changeCount, original)
        XCTAssertEqual(board.string(forType: .string), "old")

        XCTAssertTrue(board.setData(Data(), forType: extra))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("task")
        XCTAssertEqual(transaction.restore(), .restored)
        XCTAssertEqual(board.string(forType: .string), "old")
        XCTAssertEqual(board.pasteboardItems?.first?.data(forType: extra), Data())
    }

    func testLosingAccessToAnAddedRepresentationNeverAllowsRestoringOverIt() throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("old", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("task")
        let extra = NSPasteboard.PasteboardType("org.openjiuwen.test.attachment")
        let generation = board.changeCount
        board.addTypes([extra], owner: nil)
        XCTAssertEqual(board.changeCount, generation)
        XCTAssertTrue(try XCTUnwrap(board.pasteboardItems?.first).types.contains(extra))
        XCTAssertNil(board.pasteboardItems?.first?.data(forType: extra))
        XCTAssertEqual(transaction.restore(), .ownershipLost)
        XCTAssertEqual(board.changeCount, generation)
        XCTAssertTrue(try XCTUnwrap(board.pasteboardItems?.first).types.contains(extra))
    }

    func testGenuineEmptyBoardCanStillBeBorrowedAndRestored() throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        board.clearContents()
        XCTAssertEqual(board.pasteboardItems, [])
        let transaction = try PasteboardTransaction(board)
        try transaction.install("task")
        XCTAssertEqual(board.string(forType: .string), "task")
        XCTAssertEqual(transaction.restore(), .restored)
        XCTAssertEqual(board.pasteboardItems, [])
    }
}
