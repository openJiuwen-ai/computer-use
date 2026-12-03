// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeRecentWindowPasteTests: XCTestCase {
    private func process(born: UInt64 = 1) -> NativeProcessIdentity {
        .init(pid: 81, parent: 1, seconds: born, microseconds: 0, executable: "/test")
    }

    private func receipt(at time: TimeInterval) -> NativeRecentWindowPaste.Receipt {
        .init(receiver: AXUIElementCreateApplication(process().pid), postedAt: time,
              observerStamp: .init(session: "session", application: "app", incarnation: "observer", token: "observer:1"))
    }

    func testOnlyExactOriginalScopeWindowAndReceiverConsumeTheReceiptOnce() throws {
        let pastes = NativeRecentWindowPaste()
        let original = receipt(at: 10)
        pastes.record(original, scope: "surface", process: process(), window: 33)
        let receiver = original.receiver
        XCTAssertNil(pastes.consume(scope: "other", process: process(), window: 33, receiver: receiver, now: 13.4))
        XCTAssertNil(pastes.consume(scope: "surface", process: process(), window: 34, receiver: receiver, now: 13.4))
        XCTAssertNil(pastes.consume(scope: "surface", process: process(born: 2), window: 33, receiver: receiver, now: 13.4))
        let sibling = AXUIElementCreateApplication(82)
        XCTAssertNil(pastes.consume(scope: "surface", process: process(), window: 33, receiver: sibling, now: 13.4))
        let hint = try XCTUnwrap(pastes.consume(scope: "surface", process: process(), window: 33, receiver: receiver, now: 13.4))
        XCTAssertTrue(hint.receiver === original.receiver)
        XCTAssertEqual(hint.postedAt, 10)
        XCTAssertEqual(hint.observerStamp, original.observerStamp)
        XCTAssertNil(pastes.consume(scope: "surface", process: process(), window: 33, receiver: receiver, now: 13.4))
    }

    func testReceiptExpiresAndDoesNotConsumeARecordPostedAfterReadAdmission() {
        let pastes = NativeRecentWindowPaste()
        let original = receipt(at: 10), later = receipt(at: 20)
        let receiver = original.receiver
        pastes.record(original, scope: "surface", process: process(), window: 33)
        XCTAssertNil(pastes.consume(scope: "surface", process: process(), window: 33, receiver: receiver, now: 9.9))
        XCTAssertNotNil(pastes.consume(scope: "surface", process: process(), window: 33, receiver: receiver, now: 14))
        pastes.record(later, scope: "surface", process: process(), window: 33)
        XCTAssertNil(pastes.consume(scope: "surface", process: process(), window: 33, receiver: later.receiver, now: 24.001))
    }

    func testNewDispatchedAttemptInvalidatesOnlyItsPriorPasteAndScopeRetirementDropsTheRest() {
        let pastes = NativeRecentWindowPaste()
        let original = receipt(at: 10)
        let receiver = original.receiver
        for id: CGWindowID in [33, 34] {
            pastes.record(original, scope: "surface", process: process(), window: id)
        }
        pastes.record(original, scope: "other", process: process(), window: 34)
        pastes.discard(scope: "surface", process: process(), window: 33)
        XCTAssertNil(pastes.consume(scope: "surface", process: process(), window: 33, receiver: receiver, now: 11))
        pastes.retire("surface")
        XCTAssertNil(pastes.consume(scope: "surface", process: process(), window: 34, receiver: receiver, now: 11))
        XCTAssertNotNil(pastes.consume(scope: "other", process: process(), window: 34, receiver: receiver, now: 11))
    }

    func testBurstKeepsTheMostRecentReceiptsWithinTheCapacity() {
        let pastes = NativeRecentWindowPaste()
        let original = receipt(at: 10)
        let receiver = original.receiver
        for id: CGWindowID in 1...40 {
            let postedAt = 10 + Double(id) / 100
            pastes.record(.init(receiver: receiver, postedAt: postedAt, observerStamp: nil),
                          scope: "surface", process: process(), window: id)
        }
        XCTAssertNil(pastes.consume(scope: "surface", process: process(), window: 8, receiver: receiver, now: 11))
        XCTAssertNotNil(pastes.consume(scope: "surface", process: process(), window: 9, receiver: receiver, now: 11))
        XCTAssertNotNil(pastes.consume(scope: "surface", process: process(), window: 40, receiver: receiver, now: 11))
    }

    func testFinalLocalValidationYieldsTheCurrentConcreteReceiver() throws {
        let owner = process()
        let window = WindowGeometry.WindowMapping(id: 33, pid: owner.pid, frame: .zero, title: nil, width: 10, height: 10)
        let editor = AXUIElementCreateApplication(82), another = AXUIElementCreateApplication(83)
        var queries = NativeKeyboardRecipient.Queries()
        queries.focusReport = { _ in .element(editor) }
        queries.actualPID = { _ in owner.pid }
        queries.windowID = { _ in window.id }
        let recipient = try NativeKeyboardRecipient.resolve(window, using: queries)
        XCTAssertTrue(try recipient.validateFocus(using: queries) === editor)
        queries.focusReport = { _ in .element(another) }
        XCTAssertTrue(try recipient.validateFocus(using: queries) === another)
        queries.focusReport = { _ in .absent }
        XCTAssertNil(try recipient.validateFocus(using: queries))
    }
}
