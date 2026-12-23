// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeMatchingPasteboardTests: XCTestCase {
    func testExactSingleRepresentationNeedsNoPublicationButStillObservesTheEdit() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        let text = "alpha-文字-🙂"
        XCTAssertTrue(board.setString(text, forType: .string))
        let generation = board.changeCount
        var changes = 0, samples = 0, records = [[String: Any]]()
        let activity = NativeInputActivity(
            operation: "operation", step: 1, command: "clipboard_paste", intent: "paste", target: [:],
            globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(1)] }, emit: { records.append($0) })
        try await NativeInputActivity.$current.withValue(activity) {
            let transaction = try PasteboardTransaction(board)
            try await transaction.publishAfterHandoff(text, handoff: {}, didMutate: { changes += 1 })
            XCTAssertEqual(changes, 0)
            XCTAssertEqual(board.changeCount, generation)
            try transaction.validateOwnership()
            transaction.finishAtRelease { samples += 1; return true }
            let result = await transaction.finish(.scopedChordCompleted) { samples += 1; return true }
            XCTAssertEqual(samples, 1)
            XCTAssertEqual(result, .unchanged)
            XCTAssertEqual(board.changeCount, generation)
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            receipt.recordAccepted()
            receipt.dispatch = "dispatched"
            receipt.recordClipboardRestore(result, observed: transaction.editObserved ? .wholeValue : nil, mainKeyPosted: true)
            XCTAssertEqual(receipt.confirmation, "confirmed")
            let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
            XCTAssertTrue(detail.contains("unchanged"))
            XCTAssertFalse(detail.contains("restored"))
        }
        let impact = activity.finish(dispatch: "dispatched", cleanup: "complete")
        XCTAssertEqual(impact["clipboardRestoration"] as? String, "notUsed")
        let handoff = try XCTUnwrap(records.first { $0["phase"] as? String == "clipboardHandoff" })
        XCTAssertEqual(handoff["ownershipIntervalMs"] as? Double, 0)
        XCTAssertFalse(records.contains { $0["phase"] as? String == "willCall" })
        XCTAssertFalse(String(describing: records).contains(text))
    }

    func testAnotherCopyBeforeEitherDownWinsEvenIfItContainsTheSameText() async throws {
        for atModifier in [false, true] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("same", forType: .string))
            let original = board.changeCount
            let transaction = try PasteboardTransaction(board)
            try transaction.install("same")
            XCTAssertEqual(board.changeCount, original)
            if atModifier { try transaction.validateOwnership() }
            board.clearContents()
            XCTAssertTrue(board.setString("same", forType: .string))
            let later = board.changeCount
            XCTAssertThrowsError(try transaction.validateOwnership())
            let result = await transaction.finish(atModifier ? .modifierOnly : .unposted)
            XCTAssertEqual(result, .ownershipLost)
            XCTAssertEqual(board.changeCount, later)
            XCTAssertEqual(board.string(forType: .string), "same")
        }
    }

    func testSameGenerationReplacementOfAReusedValueIsNeverRestoredOrConfirmed() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("original", forType: .string))
        let generation = board.changeCount
        let transaction = try PasteboardTransaction(board)
        try transaction.install("original")
        try transaction.validateOwnership()
        XCTAssertTrue(board.setString("later", forType: .string))
        XCTAssertEqual(board.changeCount, generation)
        XCTAssertThrowsError(try transaction.validateOwnership())
        let result = await transaction.finish(.scopedChordCompleted) { true }
        XCTAssertEqual(result, .ownershipLost)
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        receipt.recordAccepted()
        receipt.recordClipboardRestore(result, observed: transaction.editObserved ? .wholeValue : nil, mainKeyPosted: true)
        XCTAssertEqual(receipt.confirmation, "unavailable")
        XCTAssertTrue(receipt.clipboardOwnershipLost)
        XCTAssertEqual(board.changeCount, generation)
        XCTAssertEqual(board.string(forType: .string), "later")
    }

    func testMatchingPlainTextCannotHideExtraDataOrDifferentUTF8() async throws {
        for sample in ["other type", "other item", "decomposed"] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            let item = NSPasteboardItem(), extra = NSPasteboardItem()
            let rich = Data("{\\rtf1\\ansi \\'e9}".utf8)
            let original = sample == "decomposed" ? "e\u{301}" : "é"
            XCTAssertTrue(item.setString(original, forType: .string))
            if sample == "other type" { XCTAssertTrue(item.setData(rich, forType: .rtf)) }
            XCTAssertTrue(extra.setString("peer", forType: .string))
            XCTAssertTrue(board.writeObjects(sample == "other item" ? [item, extra] : [item]))
            let transaction = try PasteboardTransaction(board)
            var changed = 0
            try transaction.install("é", didMutate: { changed += 1 })
            XCTAssertEqual(changed, 1)
            XCTAssertEqual(board.pasteboardItems?.count, 1)
            XCTAssertEqual(board.pasteboardItems?.first?.types, [.string])
            XCTAssertEqual(board.data(forType: .string), Data("é".utf8))
            let result = await transaction.finish(.unposted)
            XCTAssertEqual(result, .restored)
            XCTAssertEqual(board.pasteboardItems?.first?.data(forType: .string), Data(original.utf8))
            if sample == "other type" { XCTAssertEqual(board.data(forType: .rtf), rich) }
            if sample == "other item" { XCTAssertEqual(board.pasteboardItems?.last?.string(forType: .string), "peer") }
        }
    }
}
