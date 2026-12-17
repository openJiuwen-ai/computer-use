// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePasteOverlapTests: XCTestCase {
    func testSynchronousConsumerCanReturnAnExactSmallBoardBeforeTheUserPastesDuringV() async throws {
        for phase in [PasteboardTransaction.Handoff.scopedChordCompleted, .chordStarted] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("old", forType: .string))
            let tx = try PasteboardTransaction(board)
            var generationBeforeUserCopy = 0
            var records = [[String: Any]]()
            let activity = NativeInputActivity(
                operation: "probe", step: 1, command: "clipboard_paste", intent: "paste", target: [:],
                globalInputAllowed: false, snapshot: { [:] }, emit: { records.append($0) })
            try await NativeInputActivity.$current.withValue(activity) {
                try tx.install("task")
                XCTAssertEqual(board.string(forType: .string), "task")
                let initial = board.changeCount
                tx.finishDuringHold(by: ProcessInfo.processInfo.systemUptime + 0.5) {
                    XCTAssertEqual(RequestDiagnostics.observationBudget?.boundsAXReads, true)
                    return true
                }
                XCTAssertEqual(board.string(forType: .string), "old")
                XCTAssertNotEqual(board.changeCount, initial)
                XCTAssertFalse(records.contains { $0["phase"] as? String == "clipboardHandoff" })
                generationBeforeUserCopy = board.changeCount
                board.clearContents()
                XCTAssertTrue(board.setString("user", forType: .string))
                let generation = board.changeCount
                if phase == .scopedChordCompleted {
                    tx.finishAtRelease { XCTFail("the edit was already known"); return true }
                    XCTAssertTrue(records.contains { $0["phase"] as? String == "clipboardHandoff" },
                                  "release must report the handback without waiting for delivery settlement")
                }
                let result = await tx.finish(phase) { XCTFail("early return already happened"); return false }
                XCTAssertEqual(result, .restored)
                XCTAssertTrue(tx.editObserved)
                XCTAssertEqual(board.changeCount, generation)
                XCTAssertEqual(board.string(forType: .string), "user")
                let repeated = await tx.finish(phase)
                XCTAssertEqual(repeated, result)
            }
            let recorded = records.filter { $0["phase"] as? String == "clipboardHandoff" }
            XCTAssertEqual(recorded.count, 1)
            XCTAssertEqual(recorded.first?["handoff"] as? String, phase.rawValue)
            XCTAssertEqual(recorded.first?["lastObservedGeneration"] as? Int, generationBeforeUserCopy)
        }
    }

    func testCancellationAfterEarlyReturnPreservesTheEditWithoutCompletingTheChord() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("old", forType: .string))
        let tx = try PasteboardTransaction(board)
        try tx.install("task")
        tx.finishDuringHold(by: ProcessInfo.processInfo.systemUptime + 0.5) { true }
        XCTAssertEqual(board.string(forType: .string), "old")
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        receipt.dispatch = "unknown"
        receipt.recordAccepted()
        receipt.recordAccepted()
        await Task { @MainActor in
            withUnsafeCurrentTask { $0?.cancel() }
            await NativeKeyboardUnit.finishScopedPasteboard(tx, handoff: .chordStarted) { result, observed, posted in
                XCTAssertEqual(result, .restored)
                XCTAssertTrue(posted)
                XCTAssertTrue(observed)
                receipt.recordClipboardRestore(result, observed: observed ? .wholeValue : nil, mainKeyPosted: posted)
            }
        }.value
        receipt.recordFailure(CancellationError())
        XCTAssertEqual(receipt.dispatch, "partial")
        XCTAssertNotEqual(receipt.confirmation, "confirmed")
        let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
        XCTAssertTrue(detail.contains("expected edit and caret"))
        XCTAssertFalse(detail.contains("consumption was not confirmed"))
        XCTAssertNil(receipt.retryReason)
    }

    func testTheHoldSkipsALateOpportunityAndKeepsTheSameMinimum() async throws {
        for delay: TimeInterval in [0, 0.004, 0.012, 0.024] {
            var now: TimeInterval = 0
            var calls = 0, waits = [Int]()
            try await Input.sustainKey(
                preciseRelease: true, opportunity: { expires in
                    XCTAssertEqual(expires, 0.010, accuracy: 0.000_001)
                    calls += 1
                    now += 0.003
                }, clock: { now },
                waitPrecisely: { ms in
                    if waits.isEmpty { now += delay }
                    waits.append(ms)
                    now += Double(ms) / 1000
                })
            XCTAssertEqual(calls, delay < 0.008 ? 1 : 0)
            XCTAssertEqual(waits.first, 2)
            XCTAssertGreaterThanOrEqual(now, 0.015)
            XCTAssertLessThanOrEqual(now, max(0.016, 0.002 + delay) + 0.000_001)
        }
        try await Input.sustainKey(
            preciseRelease: false, opportunity: { _ in XCTFail("not a qualified local paste") },
            waitPrecisely: { _ in XCTFail("generic key delay should not change") })
    }

    func testDeferredUncertainLargeExpiredAndReplacedConsumersKeepTheOrdinaryReleasePath() async throws {
        for test in ["deferred", "otherOwner", "otherData", "same", "expired", "large", "rich", "cancelled"] {
            let changed = test == "otherOwner" || test == "otherData"
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            let original = test == "large" ? String(repeating: "a", count: 70_000) : test == "same" ? "task" : "old"
            let item = NSPasteboardItem()
            XCTAssertTrue(item.setString(original, forType: .string))
            if test == "rich" {
                XCTAssertTrue(item.setData(Data("rich".utf8), forType: .init("com.example.fixture.rich")))
            }
            XCTAssertTrue(board.writeObjects([item]))
            let tx = try PasteboardTransaction(board)
            try tx.install("task")
            let expires = ProcessInfo.processInfo.systemUptime + (test == "expired" ? -1 : 0.1)
            var reads = 0
            let probe = Task { @MainActor in
                tx.finishDuringHold(by: expires) {
                    reads += 1
                    if changed {
                        let generation = board.changeCount
                        if test == "otherOwner" { board.clearContents() }
                        XCTAssertTrue(board.setString("user", forType: .string))
                        XCTAssertEqual(board.changeCount == generation, test == "otherData")
                    }
                    return test != "deferred"
                }
            }
            if test == "cancelled" { probe.cancel() }
            await probe.value
            XCTAssertEqual(reads, (test == "deferred" || changed) ? 1 : 0, test)
            XCTAssertEqual(board.string(forType: .string), changed ? "user" : "task", test)
            tx.finishAtRelease { true }
            let outcome = await tx.finish(.scopedChordCompleted)
            XCTAssertEqual(outcome, changed ? .ownershipLost : test == "same" ? .unchanged : .restored, test)
            XCTAssertEqual(board.string(forType: .string), changed ? "user" : original, test)
        }
    }
}
