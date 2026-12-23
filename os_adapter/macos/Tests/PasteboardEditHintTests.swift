// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class PasteboardEditHintTests: XCTestCase {
    func testWaitBorrowsRegistrationAndLeavesEarlierChangeHistoryIntact() async throws {
        let owner = NSRunningApplication.current
        let process = NativeProcessIdentity(
            pid: owner.processIdentifier, parent: 1, seconds: 1, microseconds: 0, executable: "/fixture")
        var armed = false
        var services = NativeAppObserver.Services()
        services.process = { _ in
            XCTAssertFalse(armed)
            return process
        }
        services.register = { _, _ in
            XCTAssertFalse(armed)
            armed = true
            return .init(observer: nil, notifications: ["AXValueChanged", "AXLayoutChanged"], stop: {})
        }
        let observer = NativeAppObserver(services: services, watchTermination: false)
        defer { observer.stop() }
        let stamp = try XCTUnwrap(observer.status(
            owner: owner, application: "app", session: "session", expected: process).stamp)
        observer.recordEvent(pid: process.pid, incarnation: stamp.incarnation, name: "AXLayoutChanged")
        let change = Task { @MainActor in
            observer.recordEvent(pid: process.pid, incarnation: stamp.incarnation, name: "AXValueChanged")
        }
        let hint = await observer.waitAfterLatestChange(owner, stamp, 250)
        await change.value
        XCTAssertEqual(hint, ["AXValueChanged"])
        let entire = try await observer.wait(
            owner: owner, application: "app", session: "session", after: stamp.token, timeoutMs: 250)
        XCTAssertEqual(entire.events, ["AXLayoutChanged", "AXValueChanged"])
        observer.stop()
        let stopped = await observer.waitAfterLatestChange(owner, stamp, 250)
        XCTAssertTrue(stopped.isEmpty)
    }

    func testEventAdvancesOnlyOneProbeAndNeverSubstitutesForAnEdit() async throws {
        for changed in [true, false] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("old", forType: .string))
            let transaction = try PasteboardTransaction(board)
            try transaction.install("task")
            var reads = 0
            var signals = 0
            transaction.waitForEditHint = { timeout in
                signals += 1
                XCTAssertEqual(timeout, 100)
                XCTAssertEqual(board.string(forType: .string), "task")
                return true
            }
            let outcome = await transaction.finish(.scopedChordCompleted) {
                reads += 1
                if reads == 2 { XCTAssertEqual(signals, 1) }
                // An unrelated event cannot by itself release the board.
                return reads >= (changed ? 2 : 3)
            }
            XCTAssertEqual(outcome, .restored)
            XCTAssertEqual(reads, changed ? 2 : 3)
            XCTAssertEqual(signals, 1)
            XCTAssertTrue(transaction.editObserved)
            XCTAssertEqual(board.string(forType: .string), "old")
        }
    }

    func testDelayedConsumerCanSignalDuringTheRestOfTheExistingHandoff() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("old", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("task")
        let clock = ContinuousClock()
        let start = clock.now
        var ready = false
        transaction.waitForEditHint = { _ in
            if start.duration(to: clock.now) >= .milliseconds(500) { ready = true }
            return ready
        }
        let outcome = await transaction.finish(.scopedChordCompleted) { ready }
        XCTAssertEqual(outcome, .restored)
        XCTAssertTrue(transaction.editObserved)
        XCTAssertEqual(board.string(forType: .string), "old")
    }

    func testNoHintForPartialInputOrAbsentEditor() async throws {
        for handoff: PasteboardTransaction.Handoff in [.unposted, .modifierOnly, .chordStarted, .scopedChordCompleted] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("old", forType: .string))
            let transaction = try PasteboardTransaction(board)
            try transaction.install("task")
            transaction.waitForEditHint = { _ in
                XCTFail("no eligible editor")
                return true
            }
            let outcome = await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.24) {
                await transaction.finish(handoff)
            }
            XCTAssertEqual(outcome, .restored)
            XCTAssertFalse(transaction.editObserved)
        }
    }

    func testNewClipboardOwnerDuringEventWaitWins() async throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        XCTAssertTrue(board.setString("old", forType: .string))
        let transaction = try PasteboardTransaction(board)
        try transaction.install("task")
        var reads = 0
        var copied = false
        transaction.waitForEditHint = { _ in
            XCTAssertFalse(copied)
            copied = true
            board.clearContents()
            XCTAssertTrue(board.setString("new", forType: .string))
            return true
        }
        let outcome = await transaction.finish(.scopedChordCompleted) {
            reads += 1
            return false
        }
        XCTAssertEqual(outcome, .ownershipLost)
        XCTAssertEqual(reads, 2) // Initial observation and the final post-handoff check.
        XCTAssertEqual(board.string(forType: .string), "new")
        XCTAssertFalse(transaction.editObserved)
    }
}
