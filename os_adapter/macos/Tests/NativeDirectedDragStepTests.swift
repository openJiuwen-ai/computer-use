// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation
import XCTest
@testable import ComputerUseDriver

final class NativeDirectedDragStepTests: XCTestCase {
    @MainActor func testFileTransferChecksHeldMotionBeforeEachPostAndKeepsItsPairedRelease() async throws {
        let scope = NativeDragSession.Scope(session: "s", instance: "i", rootWindow: "w", surface: "v")
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        let id = UUID().uuidString
        let session = NativeDragSession()
        var moves = [CGFloat](), released = [CGFloat](), checks = [CGFloat](), leases = 0
        try await session.begin(
            parameters: ["gestureId": id, "x": 15, "y": 20, "timeoutMs": 5000], source: source,
            takeDesktop: { { leases += 1 } }, check: {}, onDispatch: {},
            post: {
                if $0.type == .leftMouseDragged { moves.append($0.location.x) }
                if $0.type == .leftMouseUp { released.append($0.location.x) }
            }, postRelease: { _ in }, onPosted: {}, scope: scope, checkFileDrag: { point in
                checks.append(point.x)
                if point.x == 31 { throw DriverError("another window owns the file drop", code: .inputUnavailable) }
            })
        do {
            try await session.move(parameters: ["gestureId": id, "x": 39, "y": 20], check: {},
                                   onDispatch: {}, onPosted: {}, scope: scope)
            XCTFail("the file path reached another window")
        } catch let error as DriverError { XCTAssertEqual(error.code, .inputUnavailable) }
        _ = await session.finish()
        XCTAssertEqual(checks, [15, 15, 23, 31])
        XCTAssertEqual(moves, [15, 23])
        XCTAssertEqual(released, [23])
        XCTAssertEqual(leases, 1)
    }

    @MainActor func testDispatchTracksTheFirstActualMoveAfterItsLastCheck() async throws {
        let directed = NativeDragSession.Scope(session: "s", instance: "i", rootWindow: "w", surface: "v")
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        for scope in [directed, .global] {
            for allowed in 0...2 {
                let id = UUID().uuidString
                let session = NativeDragSession()
                var events = [CGEventType](), dispatches = 0, checks = 0, leasesReturned = 0
                try await session.begin(
                    parameters: ["gestureId": id, "x": 15, "y": 20, "timeoutMs": 5000], source: source,
                    takeDesktop: { { leasesReturned += 1 } }, check: {}, onDispatch: {},
                    post: { events.append($0.type) }, postRelease: { _ in }, onPosted: {}, scope: scope)
                events.removeAll()
                let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
                do {
                    try await session.move(
                        parameters: ["gestureId": id, "x": 31, "y": 20],
                        check: {
                            // Pass the initial admission. Lose the target on a
                            // later live check, before or after the first move.
                            checks += 1
                            if checks > 1, events.count >= allowed {
                                throw DriverError("target changed", code: .staleTarget)
                            }
                        }, onDispatch: {
                            dispatches += 1
                            receipt.dispatch = "unknown"
                        }, onPosted: receipt.recordAccepted, scope: scope)
                    XCTAssertEqual(allowed, 2)
                    receipt.dispatch = "dispatched"
                    _ = try await session.end(parameters: ["gestureId": id], onDispatch: {}, onPosted: {}, scope: scope)
                } catch let error as DriverError {
                    XCTAssertEqual(error.code, .staleTarget)
                    receipt.recordFailure(error)
                }
                XCTAssertEqual(dispatches, allowed == 0 ? 0 : 1)
                XCTAssertEqual(receipt.dispatch, ["notDispatched", "partial", "dispatched"][allowed])
                XCTAssertEqual(receipt.acceptedCount, allowed)
                XCTAssertEqual(events, Array(repeating: .leftMouseDragged, count: allowed) + [.leftMouseUp])
                XCTAssertEqual(leasesReturned, 1)
            }
        }
    }

    @MainActor func testUsesBoundedTimerLeewayWithoutShorteningTheMovementInterval() async throws {
        var source: DispatchSourceTimer?
        let start = DispatchTime.now()
        try await NativeDirectedInputDelay.wait(12) { flags in
            XCTAssertEqual(flags, .strict)
            let timer = DispatchSource.makeTimerSource(flags: flags, queue: .global(qos: .userInitiated))
            source = timer
            return timer
        }
        XCTAssertTrue(try XCTUnwrap(source).isCancelled)
        XCTAssertGreaterThanOrEqual(DispatchTime.now(), start + .milliseconds(12))
    }

    @MainActor func testCancellationBeforeAndWhileWaitingDoesNotLeaveARunningTimer() async throws {
        for beforeStart in [true, false] {
            var source: DispatchSourceTimer?
            let started = expectation(description: "movement admitted")
            let step = Task { @MainActor in
                if beforeStart {
                    started.fulfill()
                    withUnsafeCurrentTask { $0?.cancel() }
                }
                try await NativeDirectedInputDelay.wait(3000) { flags in
                    let timer = DispatchSource.makeTimerSource(flags: flags, queue: .global(qos: .userInitiated))
                    source = timer
                    started.fulfill()
                    return timer
                }
            }
            await fulfillment(of: [started], timeout: 1)
            step.cancel()
            do {
                try await step.value
                XCTFail("a cancelled movement must not continue to dispatch")
            } catch is CancellationError {}
            if beforeStart { XCTAssertNil(source) }
            else { XCTAssertTrue(try XCTUnwrap(source).isCancelled) }
        }
    }
}
