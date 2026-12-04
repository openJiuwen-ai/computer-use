// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class AccessibilityActivationTests: XCTestCase {
    private let process = NativeProcessIdentity(pid: 123, parent: 1, seconds: 42, microseconds: 0, executable: "/test")

    func testManualAcknowledgementKeepsOneProcessBoundPreparationDeadline() {
        let activation = AccessibilityActivation()
        let reply = activation.request(
            process, isCurrent: { true }, readEnabled: { _ in false }, writeEnabled: { _ in .success }, now: { 20 })
        XCTAssertEqual(reply.kind, .requestReturned)
        let readyAt = activation.manualActivationReadyAt(process)
        XCTAssertEqual(readyAt, 22.1)

        let repeatReply = activation.request(
            process, isCurrent: { true }, readEnabled: { _ in false }, writeEnabled: { _ in XCTFail("replayed write"); return .failure },
            now: { 21 })
        XCTAssertEqual(repeatReply.kind, .alreadyAttempted)
        XCTAssertEqual(activation.manualActivationReadyAt(process), readyAt)

        let replacement = NativeProcessIdentity(pid: 123, parent: 1, seconds: 43, microseconds: 0, executable: "/test")
        XCTAssertNil(activation.manualActivationReadyAt(replacement))
    }

    func testEnabledAndUnconfirmedProviderWritesSupplyNoManualPreparationDeadline() {
        let enabled = AccessibilityActivation()
        XCTAssertEqual(enabled.request(
            process, isCurrent: { true }, readEnabled: { _ in true }, writeEnabled: { _ in .failure },
            now: { 20 }).kind, .alreadyEnabled)
        XCTAssertNil(enabled.manualActivationReadyAt(process))

        let ambiguous = AccessibilityActivation()
        _ = ambiguous.request(
            process, isCurrent: { true }, readEnabled: { _ in false }, writeEnabled: { _ in .cannotComplete },
            now: { 20 })
        XCTAssertNil(ambiguous.manualActivationReadyAt(process))

        let enhanced = AccessibilityActivation()
        _ = enhanced.request(
            process, isCurrent: { true }, readEnabled: { _ in false },
            writeEnabled: { $0 == .manual ? .attributeUnsupported : .success }, now: { 20 })
        XCTAssertNil(enhanced.manualActivationReadyAt(process))
    }
}
