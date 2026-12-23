// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import XCTest
@testable import ComputerUseDriver

final class NativeReadExpiryTests: XCTestCase {
    @MainActor private final class Clock {
        var now: TimeInterval = 0
        var releases = 0

        func lease(writable: Bool = false) throws -> NativeOperation {
            let intent = try NativeIntent(
                ["kind": writable ? "key" : "read", "parameters": [String: Any]()],
                mode: writable ? "write" : "read")
            return NativeOperation(
                timeoutMs: 1_000, writable: writable, intent: intent, target: [:],
                now: { self.now }, release: { self.releases += 1 }, cancelActive: {})
        }
    }

    @MainActor func testExpiredDirectoryLeaseUsesTheNativeDeadlineFailureAtInspect() throws {
        let clock = Clock()
        let op = try clock.lease()
        clock.now = op.deadline
        XCTAssertThrowsError(try op.check()) { error in
            let failure = Driver.requestFailure(error, cancellation: nil, effectPossible: false, method: "inspect")
            XCTAssertEqual(failure.code, "deadline_exceeded")
            XCTAssertEqual(failure.effect, .none)
            XCTAssertEqual(Driver.requestFailure(error, cancellation: .caller, effectPossible: false).code, "cancelled")
            XCTAssertEqual(Driver.requestFailure(error, cancellation: nil, effectPossible: true).effect, .possible)
        }
        XCTAssertEqual(op.finish(), "complete")
        XCTAssertEqual(clock.releases, 1)
    }

    @MainActor func testAnEarlierStopAndAWriterKeepTheirOriginalClassification() throws {
        for writable in [false, true] {
            let clock = Clock()
            let op = try clock.lease(writable: writable)
            if !writable { op.stop("finished") }
            clock.now = op.deadline
            XCTAssertThrowsError(try op.check()) { error in
                let failure = Driver.requestFailure(error, cancellation: nil, effectPossible: writable, method: "inspect")
                XCTAssertEqual(failure.code, "execution_failed")
                XCTAssertEqual(failure.effect, writable ? .possible : .none)
            }
            XCTAssertEqual(op.stopReason, writable ? "deadline_exceeded" : "finished")
            XCTAssertEqual(clock.releases, 1)
        }
    }
}
