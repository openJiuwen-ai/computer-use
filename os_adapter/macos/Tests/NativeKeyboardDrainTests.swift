// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeKeyboardDrainTests: XCTestCase {
    func testDirectedLayoutTextRequestsPromptDrainOnlyForItsActualContent() {
        var recipient = NativeKeyboardRecipient(
            pid: 42, window: 1, remoteElement: nil, presenter: 42, process: nil, axWindow: nil,
            remoteRoute: nil, endpoint: nil, endpointProcess: nil)
        let plain = NativeKeyboardDelivery.process(recipient)
        recipient.layoutText = .init(
            source: .init(id: "fixture", data: Data(), keyboardType: 0), keys: ["a": (0, [])])
        let layout = NativeKeyboardDelivery.process(recipient)
        XCTAssertTrue(layout.promptDrain(typingText: true, borrowingWindow: false))
        XCTAssertFalse(layout.promptDrain(typingText: false, borrowingWindow: false))
        XCTAssertFalse(plain.promptDrain(typingText: true, borrowingWindow: false))
        XCTAssertTrue(plain.promptDrain(typingText: false, borrowingWindow: true))
        XCTAssertFalse(NativeKeyboardDelivery.desktop.promptDrain(typingText: true, borrowingWindow: true))
    }

    func testPromptDrainPreservesTheMinimumIntervalAndInterruptedRelease() async throws {
        for mode in ["ordinary", "complete", "interrupted", "earlyWake", "notSent"] {
            var posted = [Int](), precise = [Int]()
            var lastUp: DispatchTime?
            let pair = PairedInput<Int>(
                post: {
                    posted.append($0)
                    if $0 == 2 { lastUp = .now() }
                }, canRelease: { true }, settle: {
                    await NativeDirectedInputDelay.settleDelivery(prompt: mode != "ordinary") { ms in
                        precise.append(ms)
                        if mode != "earlyWake" { try await NativeDirectedInputDelay.wait(ms) }
                    }
                })
            let task = Task { @MainActor in
                try await pair.run {
                    if mode == "notSent" { throw CancellationError() }
                    try pair.press(1, release: 2)
                    if mode == "interrupted" {
                        withUnsafeCurrentTask { $0?.cancel() }
                        throw CancellationError()
                    }
                    try pair.release()
                }
            }
            do {
                try await task.value
                XCTAssertNotEqual(mode, "notSent")
                XCTAssertNotEqual(mode, "interrupted")
            } catch is CancellationError { XCTAssertTrue(["notSent", "interrupted"].contains(mode)) }
            XCTAssertEqual(posted, mode == "notSent" ? [] : [1, 2])
            XCTAssertEqual(precise, ["ordinary", "notSent"].contains(mode) ? [] : [30])
            if mode != "notSent" {
                let released = try XCTUnwrap(lastUp)
                XCTAssertGreaterThanOrEqual(DispatchTime.now(), released + .milliseconds(30))
            }
        }
    }
}
