// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeMenuCommandTests: XCTestCase {
    private let posted = NativePreparationEffect(kind: .focusNotification, phase: .returned, detail: "", window: nil)
    private let stale = DriverError("old menu was replaced", code: .staleTarget)

    func testOnlyProcessActivationAllowsRecovery() throws {
        var recovery = NativeMenuCommand.Activation.prepared {
            XCTFail("no completed process notification")
            return true
        }
        for event in [
            NativePreparationEffect(kind: .windowSelection, phase: .returned, detail: "", window: nil),
            .init(kind: .focusNotification, phase: .returned, detail: "", window: 15),
            .init(kind: .focusNotification, phase: .willSend, detail: "", window: nil)
        ] {
            recovery.record(event)
            XCTAssertThrowsError(try recovery.check { throw stale })
        }
    }

    func testValidBindingAndUnrelatedFailuresNeverTriggerResolution() throws {
        var recovery = NativeMenuCommand.Activation.prepared {
            XCTFail("the original command did not expire")
            return true
        }
        recovery.record(posted)
        try recovery.check {}
        XCTAssertThrowsError(try recovery.check { throw CancellationError() }) {
            XCTAssertTrue($0 is CancellationError)
        }
        XCTAssertThrowsError(try recovery.check { throw DriverError("modal", code: .blockedByModal) }) {
            XCTAssertEqual(($0 as? DriverError)?.code, .blockedByModal)
        }
    }

    func testReplacementMustPassAllChecksAndCannotBeRefreshedAgain() throws {
        var resolutions = 0
        var recovery = NativeMenuCommand.Activation.prepared {
            resolutions += 1
            return true
        }
        recovery.record(posted)
        XCTAssertThrowsError(
            try recovery.check {
                if resolutions == 0 { throw DriverError("membership lost", code: .inputUnavailable) }
                throw DriverError("new modal", code: .blockedByModal)
            }
        ) { XCTAssertEqual(($0 as? DriverError)?.code, .blockedByModal) }
        recovery.record(posted)
        XCTAssertThrowsError(try recovery.check { throw stale })
        XCTAssertEqual(resolutions, 1)
    }

    func testAmbiguousReplacementPreservesTheFirstFailureAndConsumesRecovery() throws {
        var resolutions = 0
        var recovery = NativeMenuCommand.Activation.prepared {
            resolutions += 1
            return false
        }
        recovery.record(posted)
        for _ in 0..<2 {
            XCTAssertThrowsError(try recovery.check { throw stale }) {
                XCTAssertEqual(($0 as? DriverError)?.description, self.stale.description)
            }
        }
        XCTAssertEqual(resolutions, 1)
    }
}
