// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreVideo
import XCTest
@testable import ComputerUseDriver

private struct FailedStop: Error {}

@MainActor private final class PasteTestStream: WindowSharingStream {
    var entrance: CheckedContinuation<Void, Never>?
    var delayed = false
    var failsStop = false
    var starts = 0
    var stops = 0

    func startCapture() async throws {
        starts += 1
        if delayed { await withCheckedContinuation { entrance = $0 } }
    }

    func stopCapture() async throws {
        stops += 1
        if failsStop { throw FailedStop() }
    }
}

final class PasteVisibilityTests: XCTestCase {
    func testVisibleFrameAcceptsThinContentBetweenTransparentMargins() throws {
        var buffer: CVPixelBuffer?
        XCTAssertEqual(CVPixelBufferCreate(nil, 17, 9, kCVPixelFormatType_32BGRA, nil, &buffer), kCVReturnSuccess)
        let pixels = try XCTUnwrap(buffer)
        func fill(_ visible: Bool) throws {
            XCTAssertEqual(CVPixelBufferLockBaseAddress(pixels, []), kCVReturnSuccess)
            defer { CVPixelBufferUnlockBaseAddress(pixels, []) }
            let bytes = try XCTUnwrap(CVPixelBufferGetBaseAddress(pixels)).assumingMemoryBound(to: UInt8.self)
            let rowBytes = CVPixelBufferGetBytesPerRow(pixels)
            memset(bytes, 0, rowBytes * 9)
            // Leave nonzero RGB with zero alpha and nonzero padding on every row.
            for y in 0..<9 {
                bytes[y * rowBytes] = 255
                if rowBytes > 17 * 4 { memset(bytes + y * rowBytes + 17 * 4, 255, rowBytes - 17 * 4) }
                if visible { bytes[y * rowBytes + 5 * 4 + 3] = 255 }
            }
        }
        try fill(false)
        XCTAssertFalse(PasteVisibilityFrames.hasVisiblePixel(pixels))
        try fill(true)
        XCTAssertTrue(PasteVisibilityFrames.hasVisiblePixel(pixels))
    }

    @MainActor func testClearsOnlyAfterOneRealFrameThenStops() async throws {
        let stream = PasteTestStream()
        var firstFrame = false
        var retired = 0
        let lease = PasteVisibilityLease { _ in retired += 1 }
        lease.begin { .init(stream: stream, isReady: { firstFrame }, invalidate: {}) }
        await Task.yield()
        XCTAssertFalse(lease.isActive)
        firstFrame = true
        let ready = try await lease.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 0.2)
        XCTAssertTrue(ready)
        let stopped = await lease.stop()
        XCTAssertTrue(stopped)
        XCTAssertFalse(lease.isActive)
        let stoppedAgain = await lease.stop()
        XCTAssertTrue(stoppedAgain)
        XCTAssertEqual(stream.stops, 1)
        XCTAssertEqual(retired, 1)
    }

    @MainActor func testLateStartStillStopsAfterReadinessCutoff() async throws {
        let stream = PasteTestStream()
        stream.delayed = true
        let ended = expectation(description: "late stream drained")
        let lease = PasteVisibilityLease { _ in ended.fulfill() }
        lease.begin { .init(stream: stream, isReady: { true }, invalidate: {}) }
        for _ in 0..<100 where stream.entrance == nil { await Task.yield() }
        let release = try XCTUnwrap(stream.entrance)
        let ready = try await lease.waitForFrame(until: ProcessInfo.processInfo.systemUptime)
        XCTAssertFalse(ready)
        let stopped = await lease.stop()
        XCTAssertFalse(stopped)
        XCTAssertEqual(stream.stops, 0)
        release.resume()
        await fulfillment(of: [ended], timeout: 1)
        XCTAssertEqual(stream.stops, 1)
        XCTAssertFalse(lease.isActive)
    }

    @MainActor func testFailedStopKeepsResourceForShutdownRetry() async throws {
        let stream = PasteTestStream()
        stream.failsStop = true
        var retired = 0
        var events: [String] = []
        var errorCodes: [Int] = []
        let lease = PasteVisibilityLease(onEvent: { kind, error in
            events.append(kind)
            if let error { errorCodes.append(error.code) }
        }) { _ in retired += 1 }
        lease.begin { .init(stream: stream, isReady: { true }, invalidate: {}) }
        let ready = try await lease.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 0.2)
        XCTAssertTrue(ready)
        let failed = await lease.stop()
        XCTAssertFalse(failed)
        XCTAssertEqual(retired, 0)
        stream.failsStop = false
        let stopped = await lease.stop()
        XCTAssertTrue(stopped)
        XCTAssertEqual(stream.stops, 2)
        XCTAssertEqual(retired, 1)
        XCTAssertEqual(events, ["paste_visibility_started", "paste_visibility_stop_failed", "paste_visibility_stopped"])
        XCTAssertEqual(errorCodes.count, 1)
    }

    @MainActor func testUnconfirmedImagePreparationStopDoesNotLeaveReadOperationUnfinished() async throws {
        let stream = PasteTestStream()
        stream.failsStop = true
        let visibility = PasteVisibilityLease { _ in }
        visibility.begin { .init(stream: stream, isReady: { true }, invalidate: {}) }
        let ready = try await visibility.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 0.2)
        XCTAssertTrue(ready)
        let intent = try NativeIntent(["kind": "read", "parameters": [:]], mode: "read")
        let op = NativeOperation(timeoutMs: 1000, writable: false, intent: intent, target: [:],
                                 release: {}, cancelActive: {})
        let execution = NativeExecution(state: NativeDesktopState(), session: "test-session",
                                        cancelActive: {}, cancelForSharingStop: {})
        execution.current = op
        op.observationVisibility = visibility

        let reply = try await NativeResourceScope.finish(["operation": op.token], operation: { _ in op }, onEffect: {})

        XCTAssertEqual(reply["cleanup"] as? String, "unknown")
        XCTAssertFalse(execution.hasUnfinishedOperation)
        stream.failsStop = false
        let stopped = await visibility.stop()
        XCTAssertTrue(stopped)
    }

    @MainActor func testUnavailableFrameWithUnconfirmedStopReachesReadFinish() async throws {
        let stream = PasteTestStream()
        stream.failsStop = true
        let visibility = PasteVisibilityLease { _ in }
        visibility.begin { .init(stream: stream, isReady: { false }, invalidate: {}) }
        for _ in 0..<100 where stream.starts == 0 { await Task.yield() }
        XCTAssertEqual(stream.starts, 1)
        let ready = try await visibility.waitForFrame(until: ProcessInfo.processInfo.systemUptime)
        XCTAssertFalse(ready)

        let intent = try NativeIntent(["kind": "read", "parameters": [:]], mode: "read")
        let op = NativeOperation(timeoutMs: 1000, writable: false, intent: intent, target: [:],
                                 release: {}, cancelActive: {})
        try await visibility.stopAfterUnavailable { op.observationVisibility = $0 }
        let reply = try await NativeResourceScope.finish(["operation": op.token], operation: { _ in op }, onEffect: {})

        XCTAssertEqual(reply["cleanup"] as? String, "unknown")
        XCTAssertEqual(stream.stops, 2)
        stream.failsStop = false
        let stopped = await visibility.stop()
        XCTAssertTrue(stopped)
    }

    @MainActor func testCancelledPreparationHandsOffPendingNativeStartBeforeRethrow() async throws {
        let stream = PasteTestStream()
        stream.delayed = true
        let ended = expectation(description: "cancelled native start drained")
        let visibility = PasteVisibilityLease { _ in ended.fulfill() }
        visibility.begin { .init(stream: stream, isReady: { false }, invalidate: {}) }
        for _ in 0..<100 where stream.entrance == nil { await Task.yield() }
        let start = try XCTUnwrap(stream.entrance)
        var handoff: PasteVisibilityLease?
        do {
            try await visibility.stopAfterUnavailable(failure: CancellationError()) { handoff = $0 }
            XCTFail("Expected cancellation")
        } catch is CancellationError {}
        XCTAssertTrue(handoff === visibility)
        XCTAssertEqual(stream.stops, 0)
        start.resume()
        await fulfillment(of: [ended], timeout: 1)
        XCTAssertEqual(stream.stops, 1)
    }

    @MainActor func testReleaseDuringCatalogueLookupCannotStartNativeCapture() async throws {
        let stream = PasteTestStream()
        var catalogue: CheckedContinuation<PasteVisibilityLease.Source?, Never>?
        let ended = expectation(description: "released catalogue lookup retired")
        let visibility = PasteVisibilityLease { _ in ended.fulfill() }
        visibility.begin { await withCheckedContinuation { catalogue = $0 } }
        for _ in 0..<100 where catalogue == nil { await Task.yield() }
        let lookup = try XCTUnwrap(catalogue)
        var handoffs = 0
        try await visibility.stopAfterUnavailable { _ in handoffs += 1 }
        XCTAssertEqual(handoffs, 0)
        lookup.resume(returning: .init(stream: stream, isReady: { false }, invalidate: {}))
        await fulfillment(of: [ended], timeout: 1)
        XCTAssertEqual(stream.starts, 0)
        XCTAssertEqual(stream.stops, 0)
    }

    @MainActor func testCataloguePrefersExactOnScreenEntryWithoutExpanding() async throws {
        var calls = [Bool]()
        let selected = try await PasteVisibilityCapture.selectCatalogueEntry(eligible: { true }) { onScreen in
            calls.append(onScreen)
            return onScreen ? "exact on-screen entry" : "exact broad entry"
        }

        XCTAssertEqual(selected, "exact on-screen entry")
        XCTAssertEqual(calls, [true])
    }

    @MainActor func testCatalogueExpandsForMissingOrPendingOnScreenEntry() async throws {
        for pending in [false, true] {
            var calls = [Bool]()
            let selected: String? = try await PasteVisibilityCapture.selectCatalogueEntry(eligible: { true }) { onScreen in
                calls.append(onScreen)
                if onScreen {
                    if pending { throw WindowCapturePending(description: "exact entry temporarily unavailable") }
                    return nil
                }
                return "exact broad entry"
            }

            XCTAssertEqual(selected, "exact broad entry")
            XCTAssertEqual(calls, [true, false], "pending=\(pending)")
        }
    }

    @MainActor func testCatalogueDoesNotExpandAfterLosingScope() async throws {
        var eligible = true
        var calls = [Bool]()
        let selected: String? = try await PasteVisibilityCapture.selectCatalogueEntry(eligible: { eligible }) { onScreen in
            calls.append(onScreen)
            eligible = false
            return onScreen ? nil : "outside the retained scope"
        }

        XCTAssertNil(selected)
        XCTAssertEqual(calls, [true])
    }

    @MainActor func testCataloguePropagatesFatalRefusalWithoutExpanding() async throws {
        struct Refusal: Error {}
        var calls = [Bool]()
        do {
            let selected: String? = try await PasteVisibilityCapture.selectCatalogueEntry(eligible: { true }) { onScreen in
                calls.append(onScreen)
                if onScreen { throw Refusal() }
                return "unexpected broad entry"
            }
            XCTFail("Expected fatal refusal, got \(String(describing: selected))")
        } catch is Refusal {}

        XCTAssertEqual(calls, [true])
    }

    @MainActor func testCoverMustBeOtherProcessOpaqueAndAboveExactTarget() {
        let target = CGRect(x: 8, y: 8, width: 100, height: 80)
        let complete = target.insetBy(dx: -5, dy: -5)
        func row(_ wid: Int, _ owner: Int, _ frame: CGRect, alpha: Double = 1) -> [String: Any] {
            [kCGWindowNumber as String: wid, kCGWindowOwnerPID as String: owner, kCGWindowLayer as String: 0,
             kCGWindowBounds as String: frame.dictionaryRepresentation, kCGWindowAlpha as String: alpha]
        }
        func covered(_ rows: [[String: Any]]) -> Bool {
            PasteVisibilityCapture.hasOpaqueCover(rows, window: 12, owner: 34, frame: target)
        }
        let original = row(12, 34, target)
        let cover = row(16, 51, complete)
        XCTAssertTrue(covered([cover, original]))
        XCTAssertFalse(covered([original, cover]))
        XCTAssertFalse(covered([row(16, 34, complete), original]))
        XCTAssertFalse(covered([row(16, 51, complete, alpha: 0.9), original]))
        XCTAssertFalse(covered([row(16, 51, target.offsetBy(dx: 1, dy: 0)), original]))
    }
}
