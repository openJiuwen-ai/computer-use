// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Carbon
import CoreGraphics
import XCTest
@testable import ComputerUseDriver

/// Construct the same chord as a paste, with no system event delivery or real clipboard.
@MainActor final class NativeModifierReceiptTests: XCTestCase {
    private func trace(
        _ chord: Input.KeyChord, posted: Int, interrupt: Bool, transport: NativeInputActivity.Transport
    ) async throws -> (keys: [CGKeyCode], stages: [String], roles: [String], effects: Set<String>) {
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        let keys = try Input.keyEvents(chord, source: source)
        var records = [[String: Any]]()
        let activity = NativeInputActivity(
            operation: "partial", step: 1, command: "clipboard_paste", intent: "paste", target: [:],
            globalInputAllowed: transport == .globalHID, snapshot: { ["foregroundPID": Int32(1)] },
            sampleWindowOrder: { nil }, emit: { records.append($0) })
        var received = [CGKeyCode]()
        let pair = PairedInput<CGEvent>(
            post: { event in
                received.append(CGKeyCode(event.getIntegerValueField(.keyboardEventKeycode)))
                NativeInputActivity.begin(
                    device: .keyboard, transport: transport, mechanism: "test", pid: 2, event: event
                )?.returned()
            }, canRelease: { true }, settle: {})
        try await NativeInputActivity.$current.withValue(activity) {
            do {
                try await pair.run {
                    for index in 0..<posted { try pair.press(keys.downs[index], release: keys.ups[index]) }
                    if interrupt { throw CancellationError() }
                    try pair.release()
                }
                XCTAssertFalse(interrupt)
            } catch is CancellationError { XCTAssertTrue(interrupt) }
        }
        let impact = activity.finish(dispatch: interrupt ? "partial" : "dispatched", cleanup: "complete")
        let returned = records.filter { $0["phase"] as? String == "didReturn" }
        let effects = try XCTUnwrap(impact["effects"] as? [[String: Any]])
        return (
            received, returned.compactMap { $0["stage"] as? String },
            returned.compactMap { $0["eventRole"] as? String }, Set(effects.compactMap { $0["stage"] as? String })
        )
    }

    func testCancelledPasteReleasesOnlyThePostedPrefixAndRecordsCleanup() async throws {
        let paste = Input.KeyChord(code: CGKeyCode(kVK_ANSI_V), modifiers: ["super"], keyboardType: nil)
        for transport in [NativeInputActivity.Transport.process, .globalHID] {
            let prefix = try await trace(paste, posted: 1, interrupt: true, transport: transport)
            XCTAssertEqual(prefix.keys, [CGKeyCode(kVK_Command), CGKeyCode(kVK_Command)])
            XCTAssertEqual(prefix.stages, ["input", "cleanup"])
            XCTAssertEqual(prefix.roles, ["event", "release"])
            XCTAssertEqual(prefix.effects, ["input", "cleanup"])
            let both = try await trace(paste, posted: 2, interrupt: true, transport: transport)
            XCTAssertEqual(both.keys, [kVK_Command, kVK_ANSI_V, kVK_ANSI_V, kVK_Command].map(CGKeyCode.init))
            XCTAssertEqual(both.stages, ["input", "input", "cleanup", "cleanup"])
            XCTAssertEqual(both.roles, ["event", "event", "release", "release"])
        }
    }

    func testOrdinaryChordRetainsItsNormalModifierStageAndReleaseOrder() async throws {
        let key = Input.KeyChord(code: CGKeyCode(kVK_ANSI_S), modifiers: ["super", "shift"], keyboardType: nil)
        let sent = try await trace(key, posted: 3, interrupt: false, transport: .process)
        let downs = [kVK_Command, kVK_Shift, kVK_ANSI_S].map(CGKeyCode.init)
        XCTAssertEqual(sent.keys, downs + downs.reversed())
        XCTAssertEqual(sent.stages, ["input", "input", "input", "cleanup", "input", "input"])
        XCTAssertEqual(sent.roles, ["event", "event", "event", "release", "release", "release"])
    }

    func testPartialShortcutReportsTheMainDownWithoutCountingPreparationOrReleases() async throws {
        enum Stop: CaseIterable { case before, rejected, pending, unknown, posted }
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        let chord = Input.KeyChord(code: CGKeyCode(kVK_Tab), modifiers: ["shift"], keyboardType: nil)
        let events = try Input.keyEvents(chord, source: source)
        for scenario in ["key", "positioned", "desktop", "paste", "replace", "preparation"] {
            let shortcut = ["key", "positioned", "desktop"].contains(scenario)
            let transport: NativeInputActivity.Transport = scenario == "desktop" ? .globalHID : .process
            let intent = shortcut || scenario == "preparation" ? "key" : scenario
            for stop in Stop.allCases {
                let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
                if scenario == "positioned" {
                    receipt.recordNonRepeatablePreparation("window-directed positioning before key")
                }
                let activity = NativeInputActivity(
                    operation: "op", step: 1, command: "key_sequence", intent: intent, target: [:],
                    globalInputAllowed: transport == .globalHID, snapshot: { ["foregroundPID": Int32(1)] },
                    sampleWindowOrder: { nil }, emit: { _ in })
                func begin(_ event: CGEvent) -> NativeInputActivity.Effect? {
                    NativeInputActivity.begin(
                        device: .keyboard, transport: transport, mechanism: "test", pid: 2, event: event)
                }
                var posted = [CGKeyCode]()
                let pair = PairedInput<CGEvent>(post: { event in
                    posted.append(CGKeyCode(event.getIntegerValueField(.keyboardEventKeycode)))
                    begin(event)?.returned()
                }, canRelease: { true }, settle: {})
                await NativeInputActivity.$current.withValue(activity) {
                    await NativeInputActivity.$stage.withValue(scenario == "preparation" ? .preparation : .input) {
                        do {
                            try await pair.run {
                                try pair.press(events.downs[0], release: events.ups[0])
                                receipt.recordAccepted()
                                switch stop {
                                case .before: break
                                case .rejected: begin(events.downs[1])?.returned(nativeInvoked: false)
                                case .pending: _ = begin(events.downs[1])
                                case .unknown: begin(events.downs[1])?.returned(nativeInvoked: nil)
                                case .posted:
                                    try pair.press(events.downs[1], release: events.ups[1])
                                    receipt.recordAccepted()
                                }
                                throw DriverError("shortcut interrupted", code: .inputUnavailable)
                            }
                        } catch { receipt.recordFailure(error) }
                    }
                }
                let shift = CGKeyCode(kVK_Shift), tab = CGKeyCode(kVK_Tab)
                XCTAssertEqual(posted, stop == .posted ? [shift, tab, tab, shift] : [shift, shift])
                XCTAssertEqual(receipt.dispatch, "partial")
                XCTAssertEqual(receipt.errorCode, .inputUnavailable)
                XCTAssertNil(receipt.retryReason)
                let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
                XCTAssertTrue(detail.hasPrefix("shortcut interrupted"))
                if !shortcut {
                    XCTAssertEqual(detail, "shortcut interrupted")
                    continue
                }
                switch stop {
                case .before, .rejected: XCTAssertTrue(detail.contains("The main key was not posted."), detail)
                case .pending, .unknown: XCTAssertTrue(detail.contains("The main key may have been posted."), detail)
                case .posted: XCTAssertTrue(detail.contains("The main key was posted."), detail)
                }
            }
        }
    }

    func testPasteInterruptedBeforeTheMainKeyKeepsPartialDispatchWithoutClaimingAPaste() throws {
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        receipt.dispatch = "unknown"
        receipt.recordAccepted()
        receipt.recordClipboardRestore(.ownershipLost, mainKeyPosted: false)
        receipt.recordFailure(PasteboardTransaction.OwnershipChanged(
            description: "The clipboard changed before the paste command. No further input was sent."))
        let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
        XCTAssertEqual(receipt.dispatch, "partial")
        XCTAssertEqual(receipt.cleanup, "complete")
        XCTAssertFalse(detail.contains("The target may have read different content"))
        XCTAssertTrue(detail.contains("The paste command was not sent."))
        XCTAssertNil(receipt.retryReason)
    }

    func testFailurePreservesTheOriginalCauseAndDistinguishesAReleasedModifierFromPaste() throws {
        for command in [false, true] {
            for restoration in [PasteboardTransaction.RestoreResult.restored, .failed, .ownershipLost] {
                let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
                receipt.dispatch = "unknown"
                receipt.recordAccepted()
                if command { receipt.recordAccepted() }
                receipt.recordClipboardRestore(restoration, mainKeyPosted: command)
                receipt.recordFailure(DriverError("Receiver changed.", code: .staleTarget))
                XCTAssertEqual(receipt.dispatch, "partial")
                XCTAssertEqual(receipt.errorCode, .staleTarget)
                XCTAssertEqual(receipt.cleanup, restoration == .failed ? "failed" : "complete")
                XCTAssertEqual(receipt.clipboardOwnershipLost, restoration == .ownershipLost)
                XCTAssertNil(receipt.retryReason)
                let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
                XCTAssertTrue(detail.contains("Receiver changed."))
                XCTAssertEqual(detail.contains("paste command was not sent"), !command)
                XCTAssertEqual(detail.contains("different content"), command && restoration == .ownershipLost)
                XCTAssertEqual(detail.contains("consumption was not confirmed"), command && restoration == .restored)
            }
        }
    }

    func testRestorationFailureCannotReplaceAnEarlierErrorOrInventAPaste() throws {
        for accepted in [false, true] {
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            if accepted { receipt.recordAccepted() }
            receipt.recordFailure(DriverError("Receiver changed.", code: .staleTarget))
            receipt.recordClipboardRestore(.failed, mainKeyPosted: false)
            XCTAssertEqual(receipt.errorCode, .staleTarget)
            XCTAssertEqual(receipt.dispatch, accepted ? "partial" : "notDispatched")
            XCTAssertEqual(receipt.cleanup, "failed")
            let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
            XCTAssertTrue(detail.contains("Receiver changed."))
            XCTAssertTrue(detail.contains("Clipboard restoration failed."))
            XCTAssertEqual(detail.contains("Only the modifier was posted."), accepted)
        }
    }
}
