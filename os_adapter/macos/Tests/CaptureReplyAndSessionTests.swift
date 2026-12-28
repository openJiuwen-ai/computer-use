// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

final class CaptureReplyAndSessionTests: XCTestCase {
    @MainActor final class Stream: WindowSharingStream {
        var stops = 0
        func startCapture() async throws {}
        func stopCapture() async throws { stops += 1 }
    }

    @MainActor func testDiscardedNativeCallbackExpiresWithoutOccupyingNextCapture() async throws {
        let deadline = ProcessInfo.processInfo.systemUptime + 0.03
        do {
            let _: Int = try await CaptureReply.wait(until: deadline) { _ in }
            XCTFail("discarded native callback returned a result")
        } catch is RequestDeadlineExceeded {}
        let value: Int = try await CaptureReply.wait(until: deadline + 2) { reply in reply(42, nil) }
        XCTAssertEqual(value, 42)
    }

    @MainActor func testLateStartAfterCallerCancellationReleasesItsOwnStream() async throws {
        var nativeReply: (@Sendable (Int?, Error?) -> Void)?
        let drained = expectation(description: "late start was drained")
        let read = Task { @MainActor in
            let _: Int = try await CaptureReply.wait(
                until: ProcessInfo.processInfo.systemUptime + 10,
                onLateSuccess: { value in XCTAssertEqual(value, 23); drained.fulfill() }
            ) { nativeReply = $0 }
        }
        while nativeReply == nil { await Task.yield() }
        read.cancel()
        do {
            try await read.value
            XCTFail("cancelled call returned a result")
        } catch is CancellationError {}
        nativeReply?(23, nil)
        await fulfillment(of: [drained], timeout: 1)
    }

    @MainActor func testExpiredClaimAndClosedSessionLeaveOtherClientsStreamRunning() async throws {
        let abandoned = WindowSharing(), kept = WindowSharing()
        let a = Stream(), b = Stream()
        let window: CGWindowID = 197
        try await kept.stageRemoteCapture("same-id") {
            try await kept.start(b, in: window, owner: .current)
        }
        try await kept.finishRemoteCapture("same-id", commit: true)
        try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.04) {
            try await abandoned.stageRemoteCapture("same-id") {
                try await abandoned.start(a, in: window, owner: .current)
            }
        }
        let timeout = ContinuousClock.now + .seconds(2)
        while a.stops == 0 && ContinuousClock.now < timeout { try await Task.sleep(for: .milliseconds(10)) }
        XCTAssertEqual(a.stops, 1)
        await abandoned.stop()
        XCTAssertEqual(b.stops, 0)
        XCTAssertEqual(kept.startedWindowIDs, [window])
        await kept.stop()
        XCTAssertEqual(b.stops, 1)
    }

    @MainActor func testDesktopOverlayIsPerRequestAndSurvivesReconnect() async throws {
        let panel = try XCTUnwrap(NativeDesktopDecoration.PassiveWindow("523:77"))
        var sent = [String?]()
        _ = try await DesktopCapture.requestDesktopPixels([:], host: panel) { params in
            sent.append(params["passiveWindow"] as? String)
            if sent.count == 1 { throw CaptureConnectionLost() }
            return [:]
        }
        _ = try await DesktopCapture.requestDesktopPixels([:], host: nil) { params in
            sent.append(params["passiveWindow"] as? String)
            return [:]
        }
        XCTAssertEqual(sent, ["523:77", "523:77", nil])
    }

    @MainActor func testDesktopPixelsReconnectOnceUnderOriginalBudgetAndHonorRefusal() async throws {
        var calls = 0
        let result = try await DesktopCapture.requestDesktopPixels(["layout": 23]) { params in
            XCTAssertEqual(params["layout"] as? Int, 23)
            calls += 1
            if calls == 1 { throw CaptureConnectionLost() }
            return ["png": "recovered"]
        }
        XCTAssertEqual(result["png"] as? String, "recovered")
        XCTAssertEqual(calls, 2)

        calls = 0
        do {
            _ = try await DesktopCapture.requestDesktopPixels([:]) { _ in calls += 1; throw CaptureConnectionLost() }
            XCTFail("repeated disconnects should end this read")
        } catch is CaptureConnectionLost {}
        XCTAssertEqual(calls, 2)

        for failure in [WindowSharing.userStopFailure as Error, WindowCaptureRefused(description: "declined")] {
            calls = 0
            do {
                _ = try await DesktopCapture.requestDesktopPixels([:]) { _ in calls += 1; throw failure }
                XCTFail("refusal should end this read")
            } catch {}
            XCTAssertEqual(calls, 1)
        }

        calls = 0
        await RequestDiagnostics.$observationBudget.withValue(ObservationBudget(collectionDeadline: 0)) {
            do {
                _ = try await DesktopCapture.requestDesktopPixels([:]) { _ in calls += 1; throw CaptureConnectionLost() }
                XCTFail("expired budget should end this read")
            } catch { XCTAssertTrue(error is ObservationBudgetExceeded) }
        }
        XCTAssertEqual(calls, 1)
    }
}
