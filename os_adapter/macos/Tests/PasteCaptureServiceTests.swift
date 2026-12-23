// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ScreenCaptureKit
import XCTest
@testable import ComputerUseDriver

@MainActor private extension ControlledCaptureStream {
    func install(in service: PasteCaptureService) throws -> Bool {
        let source = PasteVisibilityLease.Source(stream: self, isReady: { false }, invalidate: { self.invalidated = true })
        return try service.install(id, source, until: ProcessInfo.processInfo.systemUptime + 3) { true }
    }
}

final class PasteCaptureServiceTests: XCTestCase {
    private typealias Stream = ControlledCaptureStream

    @MainActor private func eventually(_ done: () -> Bool) async throws {
        let end = ContinuousClock.now.advanced(by: .seconds(1))
        while !done(), ContinuousClock.now < end { try await Task.sleep(for: .milliseconds(1)) }
        XCTAssertTrue(done())
    }

    @MainActor private func abandon(_ stream: Stream, _ service: PasteCaptureService, cancel: Bool) async throws {
        XCTAssertTrue(try stream.install(in: service))
        let start = Task { @MainActor in
            try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + (cancel ? 2 : 0.05)) {
                _ = try await service.call("paste.start", ["id": stream.id])
            }
        }
        try await eventually { stream.startsPending }
        if cancel { start.cancel() }
        // A broken waiter must fail this test, not hang the test process.
        let watchdog = Task { @MainActor in
            try await Task.sleep(for: .milliseconds(500))
            stream.answer()
        }
        defer { watchdog.cancel() }
        do {
            try await start.value
            XCTFail("start exceeded its caller's lifetime")
        } catch is CancellationError where cancel {}
        catch is RequestDeadlineExceeded where !cancel {}
        do {
            _ = try await service.call("paste.stop", ["id": stream.id])
            XCTFail("stop acknowledged a pending native start")
        } catch is DriverError {}
        XCTAssertEqual(stream.stopCount, 0)
        XCTAssertFalse(stream.invalidated)
        XCTAssertFalse(try Stream().install(in: service))
    }

    @MainActor func testTimeoutRetainsTheActualStartAndFailedStopForRetry() async throws {
        let service = PasteCaptureService(sharing: WindowSharing()) { _ in }
        let first = Stream(), next = Stream()
        try await abandon(first, service, cancel: false)
        first.failOnce()
        first.answer()
        try await eventually { first.stopCount == 1 }
        XCTAssertFalse(try next.install(in: service))
        _ = try await service.call("paste.stop", ["id": first.id])
        XCTAssertEqual(first.stopCount, 2)
        XCTAssertTrue(first.invalidated)
        XCTAssertTrue(try next.install(in: service))
        _ = try await service.call("paste.stop", ["id": first.id])
        XCTAssertEqual(next.stopCount, 0)
        XCTAssertFalse(next.invalidated)
    }

    @MainActor func testCancelledStartReleasesOnLateFailureWithoutInterceptingTheNextStream() async throws {
        let service = PasteCaptureService(sharing: WindowSharing()) { _ in }
        let old = Stream(), next = Stream()
        try await abandon(old, service, cancel: true)
        old.answer(DriverError("denied"))
        try await eventually { old.invalidated }
        XCTAssertEqual(old.stopCount, 0)
        XCTAssertTrue(try next.install(in: service))
        let start = Task { @MainActor in
            try await service.call("paste.start", ["id": next.id])["started"] as? Bool
        }
        try await eventually { next.startsPending }
        next.answer()
        let started = try await start.value
        XCTAssertEqual(started, true)
        _ = try await service.call("paste.stop", ["id": old.id])
        XCTAssertEqual(next.stopCount, 0)
        XCTAssertFalse(next.invalidated)
        _ = try await service.call("paste.stop", ["id": next.id])
        XCTAssertEqual(next.stopCount, 1)
    }

    @MainActor func testDisconnectCannotConfirmAPendingStartButStillDrainsLateSuccess() async throws {
        for failures in 0...2 {
            let stream = Stream(failures: failures)
            weak var owner: PasteCaptureService?
            do {
                let service = PasteCaptureService(sharing: WindowSharing()) { _ in }
                owner = service
                try await abandon(stream, service, cancel: true)
                let stopped = await service.close()
                XCTAssertFalse(stopped)
            }
            stream.answer()
            try await eventually { owner == nil && stream.stopCount >= min(2, failures + 1) }
            XCTAssertEqual(stream.stopCount, min(2, failures + 1))
            XCTAssertEqual(stream.running, failures == 2)
        }
    }

    @MainActor func testExpiredBeforeNativeSubmissionDoesNotLeaveAnOwner() async throws {
        let service = PasteCaptureService(sharing: WindowSharing()) { _ in }
        let stream = Stream()
        XCTAssertTrue(try stream.install(in: service))
        do {
            _ = try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime - 1) {
                try await service.call("paste.start", ["id": stream.id])
            }
            XCTFail("expired start reached the stream")
        } catch is RequestDeadlineExceeded {}
        XCTAssertFalse(stream.startsPending)
        XCTAssertTrue(stream.invalidated)
        XCTAssertEqual(stream.stopCount, 0)
        XCTAssertTrue(try Stream().install(in: service))
    }

    @MainActor func testLateVisibilityUserStopReachesItsPendingOwner() async throws {
        let sharing = WindowSharing()
        var notices = 0
        sharing.onUserStop = { notices += 1 }
        let service = PasteCaptureService(sharing: sharing) { _ in }
        let stream = Stream()
        try await abandon(stream, service, cancel: true)
        stream.answer(NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue))
        try await eventually { stream.invalidated }
        XCTAssertEqual(notices, 1)
        XCTAssertThrowsError(try sharing.checkAvailable())
        XCTAssertEqual(stream.stopCount, 0)
    }

    @MainActor func testUserStopCannotBeLostWhenTheFirstFrameWaitHasAlreadyEnded() async throws {
        let sharing = WindowSharing()
        var notices = 0
        sharing.onUserStop = { notices += 1 }
        let service = PasteCaptureService(sharing: sharing) { _ in }
        let stream = Stream()
        XCTAssertTrue(try stream.install(in: service))
        let start = Task { @MainActor in
            _ = try await service.call("paste.start", ["id": stream.id])
        }
        try await eventually { stream.startsPending }
        stream.answer(NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue))
        do { try await start.value; XCTFail("expected user stop") }
        catch { XCTAssertTrue(WindowSharing.isUserStop(error as NSError)) }
        XCTAssertTrue(stream.invalidated)
        XCTAssertEqual(notices, 1)
        XCTAssertThrowsError(try sharing.checkAvailable())
        XCTAssertEqual(stream.stopCount, 0)
    }
}
