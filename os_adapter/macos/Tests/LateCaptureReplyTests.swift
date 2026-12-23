// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
@preconcurrency import ScreenCaptureKit
import XCTest
@testable import ComputerUseDriver

/// No call to super.startCapture or super.stopCapture. Exercise the production
/// completion-handler branch with the OS's early-stop and duplicate-stop replies.
final class ControlledCaptureStream: SCStream, @unchecked Sendable {
    let id = UUID().uuidString
    @MainActor var invalidated = false
    private let lock = NSLock()
    private var startReply: ((Error?) -> Void)?
    private var active = false
    private var stops = 0
    private var early = 0
    private var failures: Int
    func failOnce() { lock.withLock { failures = 1 } }
    var running: Bool { lock.withLock { active } }
    var startsPending: Bool { lock.withLock { startReply != nil } }
    var stopCount: Int { lock.withLock { stops } }
    var earlyCount: Int { lock.withLock { early } }

    init(failures: Int = 0) {
        self.failures = failures
        super.init(filter: SCContentFilter(), configuration: SCStreamConfiguration(), delegate: nil)
    }

    override func startCapture(completionHandler: ((Error?) -> Void)? = nil) {
        lock.withLock { startReply = completionHandler }
    }

    func answer(_ error: Error? = nil) {
        let reply = lock.withLock {
            active = error == nil
            defer { startReply = nil }
            return startReply
        }
        reply?(error)
    }

    override func stopCapture(completionHandler: ((Error?) -> Void)? = nil) {
        let result: Error? = lock.withLock {
            stops += 1
            if startReply != nil { early += 1 }
            guard active else {
                return NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.attemptToStopStreamState.rawValue)
            }
            if failures > 0 { failures -= 1; return DriverError("transient stop failure") }
            active = false
            return nil
        }
        completionHandler?(result)
    }
}

final class LateCaptureReplyTests: XCTestCase {
    @MainActor private func eventually(_ test: () -> Bool) async throws {
        let cutoff = ContinuousClock.now.advanced(by: .seconds(1))
        while !test(), ContinuousClock.now < cutoff { try await Task.sleep(for: .milliseconds(1)) }
        XCTAssertTrue(test())
    }

    @MainActor func testWindowLateFailedStopRemainsOwnedByTeardown() async throws {
        let sharing = WindowSharing()
        let stream = ControlledCaptureStream(failures: 1)
        do {
            try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.05) {
                try await sharing.withCapture {
                    try await sharing.start(stream, in: 502, owner: .current)
                }
            }
            XCTFail("the unanswered callback must expire")
        } catch {}
        XCTAssertTrue(stream.startsPending)
        XCTAssertEqual(stream.stopCount, 0)
        stream.answer()
        try await eventually { stream.stopCount == 1 }
        XCTAssertTrue(stream.running)
        XCTAssertFalse(try sharing.reuseStartedStream(in: 502, owner: .current))
        await sharing.stop()
        XCTAssertFalse(stream.running)
        XCTAssertEqual(stream.stopCount, 2)
    }

    @MainActor func testPreviewNegativeAndLateSuccessfulRepliesDischargeOnlyTheirOwnStarts() async throws {
        for error in [nil, DriverError("failed native start")] {
            let lifetimes = PreviewStreamLifetimes()
            let stream = ControlledCaptureStream()
            do {
                try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.05) {
                    try await lifetimes.start(stream)
                }
                XCTFail("the unanswered callback must expire")
            } catch is RequestDeadlineExceeded {}
            XCTAssertTrue(stream.startsPending)
            lifetimes.stop(stream)
            let pending = await lifetimes.finish()
            XCTAssertFalse(pending)
            XCTAssertEqual(stream.earlyCount, 0)
            stream.answer(error)
            try await eventually { lifetimes.isEmpty }
            let done = await lifetimes.finish()
            XCTAssertTrue(done)
            XCTAssertEqual(stream.stopCount, error == nil ? 1 : 0)
        }
    }

    @MainActor func testCancelledStartCannotAdoptANewStreamOnTheSameWindow() async throws {
        let sharing = WindowSharing()
        let old = ControlledCaptureStream(failures: 1), fresh = ControlledCaptureStream()
        var events: [Bool] = []
        sharing.onWindowStream = { _, started in events.append(started) }
        let abandoned = Task { @MainActor in try await sharing.start(old, in: 11, owner: .current) }
        try await eventually { old.startsPending }
        abandoned.cancel()
        if case .success = await abandoned.result { XCTFail("cancelled capture became available") }
        XCTAssertFalse(sharing.windowCleanupConfirmed)
        XCTAssertTrue(sharing.startedWindowIDs.isEmpty)
        let next = Task { @MainActor in try await sharing.start(fresh, in: 11, owner: .current) }
        try await eventually { fresh.startsPending }
        fresh.answer()
        try await next.value
        old.answer()
        try await eventually { old.stopCount == 1 }
        XCTAssertTrue(try sharing.reuseStartedStream(in: 11, owner: .current))
        XCTAssertEqual(fresh.stopCount, 0)
        XCTAssertEqual(events, [true])
        await sharing.stop()
        XCTAssertTrue(sharing.windowCleanupConfirmed)
        XCTAssertEqual(events, [true, false])
        XCTAssertEqual(fresh.stopCount, 1)
        XCTAssertEqual(old.stopCount, 2)
        XCTAssertFalse(old.running)
    }

    @MainActor func testDefinitiveEndDuringStartDoesNotLeaveAnUnconfirmedWindow() async throws {
        let sharing = WindowSharing()
        let stream = ControlledCaptureStream()
        let request = Task { @MainActor in try await sharing.start(stream, in: 27, owner: .current) }
        try await eventually { stream.startsPending }
        await sharing.streamStopped(stream, with: DriverError("system stopped"))
        request.cancel()
        _ = await request.result
        await sharing.stop()
        XCTAssertTrue(sharing.windowCleanupConfirmed)
        stream.answer(DriverError("start failed"))
        XCTAssertEqual(stream.stopCount, 0)
    }

    @MainActor func testPreviewLateFailedStopIsRetriedOnlyForItsOwnStream() async throws {
        let previews = PreviewStreamLifetimes()
        let old = ControlledCaptureStream(failures: 1), next = ControlledCaptureStream()
        do {
            try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.05) {
                try await previews.start(old)
            }
            XCTFail("unanswered start was accepted")
        } catch is RequestDeadlineExceeded {}
        let opening = Task { @MainActor in try await previews.start(next) }
        try await eventually { next.startsPending }
        next.answer()
        try await opening.value
        old.answer()
        try await eventually { old.stopCount == 1 }
        XCTAssertTrue(old.running)
        XCTAssertTrue(next.running)
        XCTAssertEqual(next.stopCount, 0)
        let done = await previews.finish()
        XCTAssertTrue(done)
        XCTAssertEqual(old.stopCount, 2)
        XCTAssertEqual(next.stopCount, 1)
        XCTAssertFalse(old.running)
        XCTAssertFalse(next.running)
    }

    @MainActor func testNativeUserStopDeliveredBeforeCancellationIsNotLost() async throws {
        let sharing = WindowSharing()
        let stream = ControlledCaptureStream()
        var notices = 0
        sharing.onUserStop = { notices += 1 }
        let request = Task { @MainActor in try await sharing.start(stream, in: 23, owner: .current) }
        try await eventually { stream.startsPending }
        stream.answer(NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue))
        request.cancel() // No actor turn between the real reply and cancellation.
        _ = await request.result
        XCTAssertEqual(notices, 1)
        XCTAssertThrowsError(try sharing.checkAvailable())
        XCTAssertEqual(stream.stopCount, 0)
    }

    @MainActor func testOutstandingNativeUserStopIsScopedToItsOwnReplyOrDelegate() async throws {
        let stopped = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue)
        enum Evidence { case replyFirst, delegateFirst, staleDelegate }
        for evidence in [Evidence.replyFirst, .delegateFirst, .staleDelegate] {
            let sharing = WindowSharing()
            let stream = ControlledCaptureStream()
            var notices = 0
            sharing.onUserStop = { notices += 1 }
            let request = Task { @MainActor in try await sharing.start(stream, in: 17, owner: .current) }
            try await eventually { stream.startsPending }
            request.cancel()
            _ = await request.result
            XCTAssertFalse(sharing.windowCleanupConfirmed)
            if evidence == .delegateFirst { await sharing.streamStopped(stream, with: stopped) }
            stream.answer(evidence == .staleDelegate ? DriverError("definitive failure") : stopped)
            try await eventually { sharing.windowCleanupConfirmed }
            await sharing.streamStopped(stream, with: stopped)
            XCTAssertEqual(notices, evidence == .staleDelegate ? 0 : 1, String(describing: evidence))
            XCTAssertEqual(stream.stopCount, 0)
        }
    }
}
