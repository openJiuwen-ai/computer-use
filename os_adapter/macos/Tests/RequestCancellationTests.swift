// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
@preconcurrency import ScreenCaptureKit
import XCTest
@testable import ComputerUseDriver

final class RequestCancellationTests: XCTestCase {
    // Keep the main actor inside a synchronous validation, as it would be
    // during AX reads between selecting a window and sending the next down.
    private nonisolated static func closeDuringValidation(_ lifetime: RequestLifetime) {
        let closed = DispatchSemaphore(value: 0)
        DispatchQueue.global().async {
            lifetime.inputClosed { _ = lifetime.cancel() }
            closed.signal()
        }
        XCTAssertEqual(closed.wait(timeout: .now() + 2), .success)
    }

    @MainActor func testDisconnectInterruptsNextDownWithoutWaitingForMainQueue() async {
        for posted in 0...2 {
            let lifetime = RequestLifetime()
            await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
                let started = lifetime.start {
                    await Self.exerciseDisconnectedPaste(lifetime, posted: posted)
                    continuation.resume()
                }
                XCTAssertTrue(started)
                if !started { continuation.resume() }
            }
        }
    }

    @MainActor private static func exerciseDisconnectedPaste(_ lifetime: RequestLifetime, posted: Int) async {
        var events = [String]()
        let pair = PairedInput<String>(post: { events.append($0) }, canRelease: { true }, settle: {})
        do {
            try await pair.run {
                for (index, key) in ["cmd", "v"].enumerated() {
                    try pair.press(release: key + "-up") {
                        if index == posted { Self.closeDuringValidation(lifetime) }
                        try RequestDiagnostics.checkCancellation()
                        events.append(key)
                    }
                }
                if posted == 2 { Self.closeDuringValidation(lifetime) }
                try RequestDiagnostics.checkCancellation()
                XCTFail("the disconnected request was still allowed to send input")
            }
        } catch is CancellationError {
            XCTAssertNil(lifetime.cancellation, "EOF is not an explicit cancel command")
        } catch { XCTFail(String(describing: error)) }
        XCTAssertEqual(events, [[], ["cmd", "cmd-up"], ["cmd", "v", "v-up", "cmd-up"]][posted])
    }

    @MainActor func testOnlyExplicitlyCancelledInputCanFinishItsReplyAfterInputEOF() async {
        for reason in [nil, .caller, .deadline] as [RequestLifetime.Cancellation?] {
            let lifetime = RequestLifetime()
            XCTAssertTrue(lifetime.canReply(to: "execute"))
            await withCheckedContinuation { (done: CheckedContinuation<Void, Never>) in
                let started = lifetime.start {
                    if let reason { lifetime.cancelActive(reason) }
                    Self.closeDuringValidation(lifetime)
                    _ = lifetime.cancel()
                    XCTAssertFalse(lifetime.canReply(to: "capture"))
                    XCTAssertFalse(lifetime.canReply(to: "inspect"))
                    XCTAssertFalse(lifetime.canReply(to: "finish"))
                    if case .caller = reason {
                        XCTAssertTrue(lifetime.canReply(to: "execute"))
                    } else { XCTAssertFalse(lifetime.canReply(to: "execute")) }
                    done.resume()
                }
                XCTAssertTrue(started)
                if !started { done.resume() }
            }
            XCTAssertFalse(lifetime.canReply(to: "execute"))
        }
    }

    @MainActor func testConnectionClosedRejectsPendingStartBeforeShutdownRuns() {
        let lifetime = RequestLifetime()
        Self.closeDuringValidation(lifetime)
        XCTAssertFalse(lifetime.start { XCTFail("request after EOF") })
    }

    @MainActor private final class Stream: WindowSharingStream {
        func startCapture() async throws {}
        func stopCapture() async throws {}
    }

    @MainActor func testSharingStopProjectsTheFirstCauseThroughTheRequestAndInputReceipt() async throws {
        let prior: [(RequestLifetime.Cancellation?, String)] = [
            (nil, "desktop_unavailable"), (.caller, "cancelled"), (.deadline, "deadline_exceeded"),
        ]
        for (earlierCancellation, expectedCode) in prior {
            let lifetime = RequestLifetime()
            let sharing = WindowSharing()
            let stream = Stream()
            try await sharing.start(stream, in: 501, owner: .current)
            sharing.onUserStop = { lifetime.cancelActive(.sharingStopped) }
            await withCheckedContinuation { continuation in
                XCTAssertTrue(lifetime.start {
                    await RequestDiagnostics.$lifetime.withValue(lifetime) {
                        if let earlierCancellation { lifetime.cancelActive(earlierCancellation) }
                        let userStopped = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue)
                        await sharing.streamStopped(stream, with: userStopped)
                        do {
                            try RequestDiagnostics.checkObservationBudget()
                            XCTFail("the sharing stop must cancel the active request")
                        } catch {
                            let projected = Driver.requestFailure(error, cancellation: lifetime.cancellation, effectPossible: true)
                            XCTAssertEqual(projected.code, expectedCode)
                            XCTAssertEqual(projected.effect, .possible)
                            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
                            receipt.dispatch = "unknown"
                            receipt.recordAccepted()
                            receipt.recordFailure(error)
                            XCTAssertEqual(receipt.dispatch, "partial")
                            XCTAssertEqual(receipt.acceptedCount, 1)
                            if earlierCancellation == nil {
                                XCTAssertTrue(projected.detail.contains("stopped by the user"))
                                XCTAssertTrue(projected.next.contains("computer_use_reset"))
                                XCTAssertEqual(receipt.errorCode, .desktopUnavailable)
                                XCTAssertEqual(receipt.detail, projected.detail)
                            } else {
                                XCTAssertEqual(receipt.errorCode, .executionFailed)
                            }
                        }
                    }
                    continuation.resume()
                })
            }
            XCTAssertNil(lifetime.cancellation, "a finished request must not label a later request")
        }
    }

    @MainActor func testSharingStopDoesNotOverwriteAnExistingNonCancellationFailure() {
        let projected = Driver.requestFailure(
            DriverError("terminal pixel failure", effect: .partial), cancellation: .sharingStopped, effectPossible: false)
        XCTAssertEqual(projected.code, "execution_failed")
        XCTAssertEqual(projected.detail, "terminal pixel failure")
        XCTAssertEqual(projected.effect, .partial)
    }

    @MainActor func testSharingStopClosesBetweenRequestsAndReleasesOnlyTheObjectLease() async throws {
        for global in [false, true] {
            let state = NativeDesktopState()
            let lifetime = RequestLifetime()
            let execution = NativeExecution(
                state: state, session: "test-session", cancelActive: { lifetime.cancelActive() },
                cancelForSharingStop: { lifetime.cancelActive(.sharingStopped) })
            let intent = try NativeIntent(["kind": "click", "parameters": [:], "globalInput": global], mode: "write")
            var releases = 0
            let operation = NativeOperation(
                timeoutMs: 30_000, writable: true, intent: intent, target: [:], release: { releases += 1 },
                cancelActive: { lifetime.cancelActive() })
            defer { _ = operation.finish() }
            execution.current = operation

            let stream = Stream()
            try await state.sharing.start(stream, in: 501, owner: .current)
            let stopped = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue)
            await state.sharing.streamStopped(stream, with: stopped)

            XCTAssertNil(lifetime.cancellation, "no individual RPC was active")
            if global {
                XCTAssertEqual(operation.state, .active)
                XCTAssertEqual(releases, 0)
                XCTAssertNoThrow(try operation.check(write: true))
            } else {
                XCTAssertEqual(operation.state, .closed)
                XCTAssertFalse(execution.hasUnfinishedOperation)
                XCTAssertEqual(releases, 1)
                XCTAssertThrowsError(try operation.check(write: true)) { error in
                    XCTAssertEqual((error as? DriverError)?.code, .desktopUnavailable)
                }
                XCTAssertEqual(operation.finish(), "complete")
                XCTAssertEqual(releases, 1)
            }
        }
    }

    @MainActor func testSharingStopKeepsTheCurrentLeaseUntilTheRequestUnwinds() async throws {
        let state = NativeDesktopState()
        let lifetime = RequestLifetime()
        let execution = NativeExecution(
            state: state, session: "test-session", cancelActive: { lifetime.cancelActive() },
            cancelForSharingStop: { lifetime.cancelActive(.sharingStopped) })
        let intent = try NativeIntent(["kind": "read", "parameters": [:]], mode: "read")
        var releases = 0
        let operation = NativeOperation(
            timeoutMs: 30_000, writable: false, intent: intent, target: [:], release: { releases += 1 },
            cancelActive: { lifetime.cancelActive() })
        execution.current = operation
        let stream = Stream()
        try await state.sharing.start(stream, in: 501, owner: .current)

        await withCheckedContinuation { continuation in
            XCTAssertTrue(lifetime.start {
                do {
                    try await operation.observe {
                        let stopped = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue)
                        await state.sharing.streamStopped(stream, with: stopped)
                        XCTAssertEqual(operation.state, .stopping)
                        XCTAssertEqual(releases, 0)
                    }
                    XCTFail("a cancelled observation cannot report success")
                } catch {
                    let cause = Driver.requestFailure(error, cancellation: lifetime.cancellation, effectPossible: false)
                    XCTAssertEqual(cause.code, "desktop_unavailable")
                    XCTAssertTrue(cause.detail.contains("stopped by the user"))
                }
                continuation.resume()
            })
        }
        XCTAssertEqual(operation.state, .closed)
        XCTAssertEqual(releases, 1)
    }

    @MainActor func testSharingStopPreservesAnInFlightGlobalInputStep() async throws {
        let state = NativeDesktopState(), lifetime = RequestLifetime()
        let execution = NativeExecution(
            state: state, session: "test", cancelActive: { lifetime.cancelActive() },
            cancelForSharingStop: { lifetime.cancelActive(.sharingStopped) })
        let intent = try NativeIntent(["kind": "key", "parameters": [:], "globalInput": true], mode: "write")
        let op = NativeOperation(timeoutMs: 30_000, writable: true, intent: intent, target: [:], release: {},
                                 cancelActive: { lifetime.cancelActive() })
        execution.current = op
        defer { _ = op.finish() }
        let stream = Stream()
        try await state.sharing.start(stream, in: 501, owner: .current)
        await withCheckedContinuation { continuation in
            XCTAssertTrue(lifetime.start {
                await RequestDiagnostics.$lifetime.withValue(lifetime) {
                    do {
                        _ = try await op.execute(step: 1, payload: Data()) {
                            let stopped = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue)
                            await state.sharing.streamStopped(stream, with: stopped)
                            XCTAssertNil(lifetime.cancellation)
                            XCTAssertFalse(Task.isCancelled)
                            lifetime.cancelActive(.caller)
                            XCTAssertTrue(Task.isCancelled, "the caller can still stop global input")
                            XCTAssertEqual(lifetime.cancellation?.wireCode, "cancelled")
                            return ["dispatch": "notDispatched", "cleanup": "complete"]
                        }
                    } catch { XCTFail("global input was interrupted: \(error)") }
                }
                continuation.resume()
            })
        }
        await withCheckedContinuation { continuation in
            XCTAssertTrue(lifetime.start {
                lifetime.cancelActive(.sharingStopped)
                XCTAssertTrue(Task.isCancelled, "a completed global step must not exempt the next request")
                continuation.resume()
            })
        }
    }

    @MainActor func testOnlyCaptureAccessFailureMarksPixelAccessUnavailable() throws {
        let declined = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userDeclined.rawValue)
        let refused = try XCTUnwrap(WindowCaptureRefused.systemResponse(declined))
        let denied = Driver.requestFailure(refused, cancellation: nil, effectPossible: false, method: "capture")
        XCTAssertEqual(denied.code, "capture_access_unavailable")
        XCTAssertEqual(denied.detail, declined.localizedDescription)
        let stopped = Driver.requestFailure(
            CancellationError(), cancellation: .sharingStopped, effectPossible: false, method: "capture")
        XCTAssertEqual(stopped.code, "capture_access_unavailable")
        XCTAssertTrue(stopped.next.contains("computer_use_reset"))
        let unavailable = Driver.requestFailure(
            DriverError("desktop unavailable", code: .desktopUnavailable), cancellation: nil,
            effectPossible: false, method: "capture")
        XCTAssertEqual(unavailable.code, "desktop_unavailable")
    }
}
