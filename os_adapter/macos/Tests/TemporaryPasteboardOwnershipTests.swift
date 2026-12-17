// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class TemporaryPasteboardOwnershipTests: XCTestCase {
    func testUnreadableSampleDoesNotInventAnInterveningCopy() throws {
        for matching in [false, true] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("original", forType: .string))
            var missing = 0
            let transaction = try PasteboardTransaction(board, readItems: {
                if missing > 0 { missing -= 1; return nil }
                return board.pasteboardItems
            })
            missing = 1
            try transaction.install(matching ? "original" : "temporary")
            missing = 1
            try transaction.validateOwnership()
            missing = 2
            XCTAssertThrowsError(try transaction.validateOwnership()) {
                XCTAssertFalse($0 is PasteboardTransaction.OwnershipChanged)
            }
            missing = 1
            XCTAssertEqual(transaction.restore(), matching ? .unchanged : .restored)
            XCTAssertEqual(board.string(forType: .string), "original")
        }
    }

    func testCopyDuringFailedReadWinsOverAnyRetry() throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("original", forType: .string))
        var copy = false
        let transaction = try PasteboardTransaction(board, readItems: {
            if copy {
                copy = false
                board.clearContents()
                XCTAssertTrue(board.setString("later", forType: .string))
                return nil
            }
            return board.pasteboardItems
        })
        copy = true
        XCTAssertThrowsError(try transaction.install("temporary")) {
            XCTAssertTrue($0 is PasteboardTransaction.OwnershipChanged)
        }
        XCTAssertEqual(board.string(forType: .string), "later")
    }

    func testDesktopPasteCannotPublishBeforeItsChordAndInputSourceAreReady() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("original", forType: .string))
        let transaction = try PasteboardTransaction(board)
        let initial = board.changeCount
        var effects = 0, checks = 0
        let receipt = NativeExecutionReceipt(target: [:], onEffect: { effects += 1 })
        // Stop at or before Input's own admission, downstream from chord
        // encoding and source creation. This test never permits global input.
        do {
            try await NativeInputAuthorization.$globalInputRequested.withValue(true) {
                try await NativeInputAuthorization.$globalInputAllowed.withValue(false) {
                    try await NativeGlobalInputUnit.deliverPaste(
                        "temporary", transaction: transaction, receipt: receipt, check: {
                            checks += 1
                            if checks > 1 { throw CancellationError() }
                        }, recordDispatch: { XCTFail("no key may be posted") })
                }
            }
            XCTFail("desktop input was disabled")
        } catch let failure as DriverError {
            XCTAssertTrue([FailureCode.permissionRequired, .desktopUnavailable, .inputUnavailable].contains(failure.code))
        }
        XCTAssertEqual(receipt.dispatch, "notDispatched")
        XCTAssertTrue(receipt.preparation.isEmpty)
        XCTAssertEqual(effects, 0)
        XCTAssertEqual(board.changeCount, initial)
        XCTAssertEqual(board.string(forType: .string), "original")
    }

    func testDesktopPastePreparationRecordsOnlyActualMutations() async throws {
        for interveningCopy in [true, false] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("old", forType: .string))
            let transaction = try PasteboardTransaction(board)
            var effects = 0
            let receipt = NativeExecutionReceipt(target: [:], onEffect: { effects += 1 })
            if interveningCopy {
                board.clearContents()
                XCTAssertTrue(board.setString("new", forType: .string))
            }
            do {
                try transaction.install("task", didMutate: { receipt.recordPreparation("temporary clipboard payload") })
                XCTAssertFalse(interveningCopy)
            } catch is PasteboardTransaction.OwnershipChanged { XCTAssertTrue(interveningCopy) }
            let result = await transaction.finish(.unposted)
            receipt.recordClipboardRestore(result, mainKeyPosted: false)
            XCTAssertEqual(receipt.dispatch, "notDispatched")
            XCTAssertEqual(result, interveningCopy ? .notUsed : .restored)
            XCTAssertEqual(receipt.preparation, interveningCopy ? [] : ["temporary clipboard payload"])
            XCTAssertEqual(effects, interveningCopy ? 0 : 1)
            XCTAssertEqual(board.string(forType: .string), interveningCopy ? "new" : "old")
        }
    }

    func testOnlyTheTemporaryPayloadRequestsLocalDeviceAvailability() throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("original", forType: .string))
        let original = board.changeCount
        let transaction = try PasteboardTransaction(board)
        var preparations = [NSPasteboard.ContentsOptions]()
        try transaction.install("task", prepare: { options in
            preparations.append(options)
            return board.prepareForNewContents(with: options)
        })
        XCTAssertEqual(board.changeCount, original + 1)
        XCTAssertEqual(board.string(forType: .string), "task")
        XCTAssertEqual(transaction.restore(), .restored)
        XCTAssertEqual(board.changeCount, original + 2)
        XCTAssertEqual(board.string(forType: .string), "original")
        XCTAssertEqual(preparations, [.currentHostOnly])
    }

    func testCancellationDuringPreparationCannotPublishButMustFinishRestoringAfterClear() async throws {
        for interrupted in [0, 1] {
            try await Task { @MainActor in
                let board = NSPasteboard.withUniqueName()
                defer { board.releaseGlobally() }
                XCTAssertTrue(board.setString("original", forType: .string))
                let transaction = try PasteboardTransaction(board)
                let initial = board.changeCount
                var attempts = 0, invoked = [Bool](), preparations = 0
                let activity = NativeInputActivity(
                    operation: "operation", step: 1, command: "clipboard_paste", intent: "paste", target: [:],
                    globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(42)] },
                    emit: { record in
                        if let called = record["nativeInvoked"] as? Bool {
                            invoked.append(called)
                            XCTAssertNotEqual(board.string(forType: .string), "task")
                        }
                        guard record["phase"] as? String == "willCall" else { return }
                        if attempts == interrupted { withUnsafeCurrentTask { $0?.cancel() } }
                        attempts += 1
                    })
                let result = try await NativeInputActivity.$current.withValue(activity) {
                    do {
                        try await transaction.publishAfterHandoff(
                            "task", handoff: {}, didMutate: { preparations += 1 })
                        XCTFail("the task was cancelled while sampling the clipboard")
                    } catch is CancellationError {}
                    return await transaction.finish(.unposted)
                }
                XCTAssertEqual(invoked, interrupted == 0 ? [false] : [true, false, true, true])
                XCTAssertEqual(preparations, interrupted)
                XCTAssertEqual(result, interrupted == 0 ? .notUsed : .restored)
                XCTAssertEqual(board.changeCount, initial + 2 * interrupted)
                XCTAssertEqual(board.string(forType: .string), "original")
            }.value
        }
    }

    func testExternalCopyAtTheNativeBoundaryWinsEachPublishAndRestoreStep() async throws {
        // The activity recorder takes snapshots between preflight and the OS
        // call. Trigger an independent copy at the last observable point.
        for interrupted in 0..<4 {
            for clear in [true, false] {
                let board = NSPasteboard.withUniqueName()
                defer { board.releaseGlobally() }
                XCTAssertTrue(board.setString("original", forType: .string))
                var generation: Int?, attempts = 0, skipped = 0, notified = false
                let activity = NativeInputActivity(
                    operation: "operation", step: 1, command: "clipboard_paste", intent: "paste", target: [:],
                    globalInputAllowed: false, snapshot: { ["foregroundPID": Int32(42)] },
                    emit: { record in
                        if record["phase"] as? String == "didReturn", record["nativeInvoked"] as? Bool == false {
                            skipped += 1
                        }
                        guard record["phase"] as? String == "willCall" else { return }
                        defer { attempts += 1 }
                        guard attempts == interrupted else { return }
                        let prior = board.changeCount
                        if clear { board.clearContents() }
                        XCTAssertTrue(board.setString("user", forType: .string))
                        generation = board.changeCount
                        if !clear { XCTAssertEqual(generation, prior) }
                    })
                let transaction = try PasteboardTransaction(board)
                await NativeInputActivity.$current.withValue(activity) {
                    do {
                        try await transaction.publishAfterHandoff("task", handoff: {}, didMutate: { notified = true })
                        XCTAssertGreaterThanOrEqual(interrupted, 2)
                    } catch is PasteboardTransaction.OwnershipChanged {
                        XCTAssertLessThan(interrupted, 2)
                    } catch { XCTFail("missing clipboard ownership signal: \(error)") }
                    let outcome = await transaction.finish(.unposted)
                    XCTAssertEqual(outcome, interrupted == 0 ? .notUsed : .ownershipLost)
                    activity.recordClipboardRestoration(outcome)
                }
                XCTAssertEqual(notified, interrupted > 0)
                XCTAssertEqual(attempts, interrupted + 1)
                XCTAssertEqual(skipped, 1)
                XCTAssertEqual(board.changeCount, try XCTUnwrap(generation))
                XCTAssertEqual(board.pasteboardItems?.compactMap { $0.string(forType: .string) }, ["user"])
                let actual = activity.finish(dispatch: "notDispatched", cleanup: "complete")
                XCTAssertEqual(actual["clipboardRestoration"] as? String, interrupted == 0 ? "notUsed" : "ownershipLost")
            }
        }
    }
}
