// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Carbon
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePastePostBoundaryTests: XCTestCase {
    func testCopyDuringKeyActivityPreventedBeforePostingAndOnlyHeldEventsAreReleased() async throws {
        let recipient = NativeKeyboardRecipient(
            pid: 5678, window: 41, remoteElement: nil, presenter: 5678, process: nil, axWindow: nil,
            remoteRoute: nil, endpoint: nil, endpointProcess: nil)
        try await simulatePaste(.process(recipient), duringActivity: true)
    }

    func testDesktopPasteChecksOwnershipAfterActivityAndPermissionBeforeMarkingTheDown() async throws {
        try await simulatePaste(.desktop, duringActivity: true)
        try await simulatePaste(.desktop, duringActivity: false)
    }

    func testDesktopPasteStillChecksCancellationAfterReadingTheClipboard() throws {
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        let transaction = try PasteboardTransaction(board)
        try transaction.install("task")
        let dispatch = NativeGlobalInputUnit.pasteDispatch(
            transaction, check: {}, recordDispatch: { XCTFail("the request expired before posting") })
        XCTAssertThrowsError(try RequestDiagnostics.$deadline.withValue(0) {
            try dispatch {}
        }) { XCTAssertTrue($0 is RequestDeadlineExceeded) }
        XCTAssertEqual(transaction.restore(), .restored)
    }

    private func simulatePaste(_ delivery: NativeKeyboardDelivery, duringActivity: Bool) async throws {
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        let events = try Input.keyEvents(
            .init(code: CGKeyCode(kVK_ANSI_V), modifiers: ["super"], keyboardType: nil), source: source)
        for copiedAt in [0, 1, 2] {
            let board = NSPasteboard.withUniqueName()
            defer { board.releaseGlobally() }
            XCTAssertTrue(board.setString("original", forType: .string))
            let transaction = try PasteboardTransaction(board)
            try transaction.install("task")
            var attempts = 0, marked = 0, records = [Bool](), posted = [CGKeyCode]()
            func copyWhenDue() {
                defer { attempts += 1 }
                if attempts == copiedAt {
                    board.clearContents()
                    XCTAssertTrue(board.setString("user", forType: .string))
                }
            }
            let activity = NativeInputActivity(
                operation: "operation", step: 1, command: "clipboard_paste", intent: "paste", target: [:],
                globalInputAllowed: delivery.isGlobal, snapshot: { ["foregroundPID": Int32(42)] }, emit: { record in
                    if let invoked = record["nativeInvoked"] as? Bool { records.append(invoked) }
                    if duringActivity, record["phase"] as? String == "willCall" { copyWhenDue() }
                })
            let dispatch: NativeUnitBoundary.Dispatch
            if delivery.isGlobal {
                dispatch = NativeGlobalInputUnit.pasteDispatch(
                    transaction, check: { if !duringActivity { copyWhenDue() } }, recordDispatch: { marked += 1 })
            } else {
                dispatch = { check in
                    try check()
                    try transaction.validateOwnership()
                    marked += 1
                }
            }
            func send(_ event: CGEvent) {
                posted.append(CGKeyCode(event.getIntegerValueField(.keyboardEventKeycode)))
            }
            let pair = PairedInput<CGEvent>(post: send, canRelease: { true }, settle: {})
            try await NativeInputActivity.$current.withValue(activity) {
                do {
                    try await pair.run {
                        for i in events.downs.indices {
                            let down = events.downs[i]
                            try pair.press(release: events.ups[i]) {
                                try delivery.submitKey(down, checking: { try dispatch {} }, post: { send(down) })
                            }
                        }
                        try pair.release()
                    }
                    XCTAssertEqual(copiedAt, 2)
                } catch is PasteboardTransaction.OwnershipChanged { XCTAssertLessThan(copiedAt, 2) }
            }
            let command = CGKeyCode(kVK_Command), paste = CGKeyCode(kVK_ANSI_V)
            XCTAssertEqual(posted, [[], [command, command], [command, paste, paste, command]][copiedAt])
            XCTAssertEqual(records, [[false], [true, false], [true, true]][copiedAt])
            XCTAssertEqual(marked, copiedAt)
            XCTAssertEqual(transaction.restore(), copiedAt == 2 ? .restored : .ownershipLost)
            XCTAssertEqual(board.string(forType: .string), copiedAt == 2 ? "original" : "user")
        }
    }
}
