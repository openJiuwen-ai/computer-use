// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreVideo
import ScreenCaptureKit
import XCTest
@testable import ComputerUseDriver

private struct FailedStop: Error {}

@MainActor private final class PasteTestStream: WindowSharingStream {
    var entrance: CheckedContinuation<Void, Never>?
    var delayed = false
    var failsStop = false
    var startError: Error?
    var stopError: Error?
    var starts = 0
    var stops = 0

    func startCapture() async throws {
        starts += 1
        if delayed { await withCheckedContinuation { entrance = $0 } }
        if let startError { throw startError }
    }

    func stopCapture() async throws {
        stops += 1
        if let stopError { throw stopError }
        if failsStop { throw FailedStop() }
    }
}

final class PasteVisibilityTests: XCTestCase {
    func testReadVisibilityKeepsTheExactElementTarget() throws {
        var target: [String: Any] = ["session": "session", "instance": "app", "rootWindow": "root",
                                     "surface": "child", "node": "status", "capture": NSNull()]
        func begin(_ mode: String = "read") throws -> NativeBeginRequest {
            try NativeBeginRequest([
                "mode": mode, "target": target, "intent": [
                    "kind": mode == "read" ? "read" : "click", "parameters": ["windowVisibility": true],
                ] as [String: Any],
            ] as [String: Any])
        }

        let request = try begin()
        XCTAssertTrue(request.intent.windowVisibility)
        XCTAssertEqual(try NativeTarget(request.value["target"]).node, "status")
        XCTAssertFalse(try begin("write").intent.windowVisibility)
        target["node"] = NSNull()
        XCTAssertTrue(try begin().intent.windowVisibility)
        target["capture"] = "image"
        XCTAssertThrowsError(try begin())
        target["capture"] = NSNull()
        target["rootWindow"] = NSNull()
        XCTAssertThrowsError(try begin())
    }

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

    @MainActor func testCoveredWheelUsesTheTranslatedPixelAndOnlyItsLocalWebReceiver() throws {
        let window = AXUIElementCreateApplication(21), leaf = AXUIElementCreateApplication(22)
        let area = AXUIElementCreateApplication(23)
        let mapping = WindowGeometry.WindowMapping(id: 9, pid: 21,
            frame: CGRect(x: -748, y: 39, width: 390, height: 320), title: nil, width: 780, height: 640)
        let pixel = CGPoint(x: 546, y: 122)
        var query = NativePointerRecipient.Queries()
        var points = [CGPoint]()
        query.serviceHit = { pid, point, _ in
            XCTAssertEqual(pid, mapping.pid)
            points.append(point)
            return leaf
        }
        query.systemHit = { _ in XCTFail("the covering application's hit cannot choose the recipient"); return nil }
        func sample(
            _ at: CGPoint, receiver: pid_t? = 21, sameWindow: Bool = true, localWebContent: Bool = true
        ) throws -> AXUIElement? {
            var local = query
            local.actualPID = { CFEqual($0, leaf) ? receiver : nil }
            local.belongs = { value, native, host in
                sameWindow && CFEqual(value, leaf) && CFEqual(native, window) && host.id == 9
            }
            local.webArea = { value, host, provider in
                localWebContent && CFEqual(value, leaf) && host.id == 9 && provider == host.pid ? area : nil
            }
            return try NativePointerVisibility.capturedArea(pixel: at, in: mapping, window: window,
                until: .infinity, using: local)
        }
        XCTAssertTrue(CFEqual(try XCTUnwrap(sample(pixel)), area))
        XCTAssertEqual(points, [CGPoint(x: -475, y: 100)])
        XCTAssertNil(try sample(CGPoint(x: 780, y: 122)))
        XCTAssertEqual(points.count, 1)
        XCTAssertNil(try sample(pixel, receiver: 24))
        XCTAssertNil(try sample(pixel, receiver: nil))
        XCTAssertNil(try sample(pixel, sameWindow: false))
        XCTAssertNil(try sample(pixel, localWebContent: false))
        query.serviceHit = { _, _, _ in nil }
        XCTAssertNil(try sample(pixel))
        query.serviceHit = { _, _, _ in throw CancellationError() }
        XCTAssertThrowsError(try sample(pixel)) { XCTAssertTrue($0 is CancellationError) }
    }

    @MainActor func testWheelVisibilityBracketsOneDispatchAndCleansUpAfterFailure() async throws {
        enum Trial { case blocked, ready, unavailable, stopFailed }
        enum Failure: Error { case targetChanged }
        for trial in [Trial.blocked, .ready, .unavailable, .stopFailed] {
            let receipt = NativeExecutionReceipt(target: [:]) {}
            let stream = PasteTestStream()
            stream.failsStop = trial == .stopFailed
            let lease = PasteVisibilityLease { _ in }
            var attempts = 0
            do {
                try await NativePointerVisibility.withStream(
                    receipt: receipt, preparation: "scroll",
                    prepare: { onStart, _ in
                        guard trial != .unavailable else { return nil }
                        lease.begin(onStart: onStart) {
                            .init(stream: stream, isReady: { true }, invalidate: {})
                        }
                        let ready = try await lease.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 1)
                        XCTAssertTrue(ready)
                        return lease
                    }, input: {
                        attempts += 1
                        XCTAssertEqual(lease.isActive, trial != .unavailable)
                        if trial == .blocked { throw Failure.targetChanged }
                        receipt.recordAccepted()
                    })
                XCTAssertNotEqual(trial, .blocked)
            } catch Failure.targetChanged {
                XCTAssertEqual(trial, .blocked)
            }
            XCTAssertEqual(attempts, 1)
            XCTAssertEqual(receipt.preparation.count, trial == .unavailable ? 0 : 1)
            XCTAssertEqual(receipt.acceptedCount, trial == .blocked ? 0 : 1)
            XCTAssertEqual(receipt.cleanup, trial == .stopFailed ? "unknown" : "complete")
            XCTAssertEqual(stream.stops, trial == .unavailable ? 0 : 1)
            XCTAssertFalse(lease.isActive)
            if trial == .stopFailed {
                stream.failsStop = false
                let stopped = await lease.stop()
                XCTAssertTrue(stopped)
            }
        }
    }

    @MainActor func testVisibilityTransitionHintOnlyFollowsStartedStreamsOnTheirOriginalWindows() async throws {
        let now = ContinuousClock.now
        let process = NativeProcessIdentity(pid: 12, parent: 3, seconds: 100, microseconds: 0, executable: "/fixture")
        let reusedPID = NativeProcessIdentity(pid: 12, parent: 3, seconds: 101, microseconds: 0, executable: "/fixture")
        var changes = WindowSharing.RecentVisibility()
        XCTAssertNil(changes.owner(90, at: now))
        changes.stopped(90, owner: process, at: now)
        changes.stopped(91, owner: reusedPID, at: now + .seconds(1))
        XCTAssertNil(changes.owner(92, at: now + .seconds(1)))
        XCTAssertNotEqual(changes.owner(90, at: now + .seconds(1)), reusedPID)
        XCTAssertEqual(changes.owner(90, at: now + .milliseconds(1533)), process)
        XCTAssertNil(changes.owner(90, at: now + .seconds(2)))
        XCTAssertEqual(changes.owner(91, at: now + .seconds(2)), reusedPID)
        changes.stopped(90, owner: reusedPID, at: now + .seconds(3))
        XCTAssertNil(changes.owner(91, at: now + .seconds(3)))
        XCTAssertEqual(changes.owner(90, at: now + .seconds(3)), reusedPID)
        let unavailable = PasteVisibilityLease { _ in }
        unavailable.begin { nil }
        let ready = try await unavailable.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 1)
        XCTAssertFalse(ready)
        XCTAssertFalse(unavailable.didStart)
    }

    @MainActor func testCoveredDragKeepsItsStreamUntilTheOnlyReleaseAndReportsUnconfirmedCleanup() async throws {
        enum Ending: CaseIterable { case normal, cancelled, expired, disconnected, invalidMove, failedStop }
        let runtime = NativeExecution(state: NativeDesktopState(), session: "s", cancelActive: {}, cancelForSharingStop: {})
        let base = runtime.controlAccess
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        let scope = NativeDragSession.Scope(session: "s", instance: "app", rootWindow: "w", surface: "w")
        let target = try XCTUnwrap(scope.target)
        for ending in Ending.allCases {
            let stream = PasteTestStream(), lease = PasteVisibilityLease { _ in }
            stream.failsStop = ending == .failedStop
            lease.begin { .init(stream: stream, isReady: { true }, invalidate: {}) }
            let ready = try await lease.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 1)
            XCTAssertTrue(ready)
            let gesture = UUID().uuidString
            final class Time { var now: TimeInterval = 0 }
            let time = Time()
            let session = NativeDragSession(now: { time.now })
            let access = NativeControlAccess(scopes: base.scopes, units: base.units, captures: base.captures,
                desktop: base.desktop, objects: base.objects, accessibilityActivation: base.accessibilityActivation,
                sharing: base.sharing, contracts: base.contracts, drags: session, recordEffect: {})
            var releases = 0, calls = [CGEventType]()
            try await session.begin(
                parameters: ["gestureId": gesture, "timeoutMs": 5000, "x": 3, "y": 4], source: source,
                takeDesktop: { {
                    XCTAssertEqual(stream.stops, 1)
                    releases += 1
                } },
                check: {}, onDispatch: {}, post: { event in
                    XCTAssertTrue(lease.isActive)
                    calls.append(event.type)
                }, postRelease: { _ in XCTFail("unexpected physical deadline") }, onPosted: {}, scope: scope,
                windowID: 23, finishPreparation: { await lease.stop() })
            XCTAssertTrue(lease.isActive)
            XCTAssertTrue(lease.didStart)
            XCTAssertEqual(releases, 0)
            let next: [String: Any] = ["gestureId": gesture, "x": 4, "y": 4]
            try await session.move(parameters: next, check: {}, onDispatch: {}, onPosted: {}, scope: scope, windowID: 23)
            switch ending {
            case .normal, .failedStop: break
            case .cancelled: await session.finish(reason: .cancelled)
            case .expired: time.now = 6
            case .disconnected: await session.finish(reason: .connectionClosed)
            case .invalidMove:
                do {
                    try await session.move(parameters: next, check: {}, onDispatch: {}, onPosted: {}, scope: scope, windowID: 88)
                    XCTFail("move on a different window")
                } catch let error as DriverError { XCTAssertEqual(error.code, .staleTarget) }
            }
            for attempt in 0...1 {
                let intent = try NativeIntent(["kind": "drag_end", "parameters": ["gestureId": gesture]], mode: "write")
                let op = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target,
                                         release: {}, cancelActive: {})
                defer { _ = op.finish() }
                let receipt = NativeExecutionReceipt(target: target, onEffect: {})
                try await NativeAppDragUnit.run(op, target: target, receipt: receipt, access: access)
                let sent = attempt == 0 && (ending == .normal || ending == .failedStop)
                XCTAssertEqual(receipt.dispatch, sent ? "dispatched" : "notDispatched")
                XCTAssertEqual(receipt.acceptedCount, sent ? 1 : 0)
                // The release can post after the application has already ended its own drag session.
                let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
                XCTAssertEqual(detail.contains("release dispatched"), sent)
                XCTAssertEqual(receipt.cleanup, ending == .failedStop ? "unknown" : "complete")
            }
            XCTAssertEqual(releases, 1)
            XCTAssertEqual(stream.stops, 1)
            XCTAssertFalse(session.cleanupUnconfirmed(for: UUID().uuidString))
            XCTAssertEqual(calls, [.mouseMoved, .leftMouseDown, .leftMouseDragged, .leftMouseDragged, .leftMouseUp])
            XCTAssertFalse(lease.isActive)
            stream.failsStop = false
            let stopped = await lease.stop()
            XCTAssertTrue(stopped)
            XCTAssertEqual(stream.stops, ending == .failedStop ? 2 : 1)
        }
    }

    @MainActor func testReleasedVisibilitySourceNeverRecordsALateStart() async throws {
        for releaseFirst in [false, true] {
            let stream = PasteTestStream()
            let settled = expectation(description: "source started or retired")
            let lease = PasteVisibilityLease(onEvent: { kind, _ in
                if kind == "paste_visibility_started" { settled.fulfill() }
            }, onEnd: { _ in
                if releaseFirst { settled.fulfill() }
            })
            var starts = 0
            lease.begin(onStart: {
                XCTAssertEqual(stream.starts, 0)
                starts += 1
            }) {
                .init(stream: stream, isReady: { false }, invalidate: {})
            }
            if releaseFirst { lease.release() }
            await fulfillment(of: [settled], timeout: 1)
            let stopped = await lease.stop()
            XCTAssertTrue(stopped)
            XCTAssertEqual(starts, releaseFirst ? 0 : 1, "starting a stream and receiving a frame are separate")
            XCTAssertEqual(stream.starts, starts)
        }
    }

    @MainActor func testWaitingForFrameDoesNotPollAnUnchangedStream() async throws {
        let stream = PasteTestStream()
        var probes = 0
        let lease = PasteVisibilityLease { _ in }
        lease.begin {
            .init(stream: stream, isReady: { probes += 1; return false }, invalidate: {})
        }
        for _ in 0..<100 where !lease.didStart { await Task.yield() }
        XCTAssertTrue(lease.didStart)
        let ready = try await lease.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 0.12)
        XCTAssertFalse(ready)
        // Check once on entry and once at the deadline. A producer
        // notification, not a timer loop, can warrant another read.
        XCTAssertLessThanOrEqual(probes, 2)
        let stopped = await lease.stop()
        XCTAssertTrue(stopped)
        XCTAssertEqual(stream.stops, 1)
    }

    @MainActor func testCancellingOneFrameWaitLeavesTheOtherWaitingForTheSource() async throws {
        let stream = PasteTestStream()
        let lease = PasteVisibilityLease { _ in }
        let entered = expectation(description: "both waiters saw no frame")
        entered.expectedFulfillmentCount = 2
        let ready = expectation(description: "remaining waiter saw the first frame")
        var frame = false
        lease.begin {
            .init(stream: stream, isReady: {
                if !frame { entered.fulfill() }
                return frame
            }, invalidate: {})
        }
        let deadline = ProcessInfo.processInfo.systemUptime + 5
        let first = Task { try await lease.waitForFrame(until: deadline) }
        let second = Task {
            let active = try await lease.waitForFrame(until: deadline)
            ready.fulfill()
            return active
        }
        await fulfillment(of: [entered], timeout: 1)
        first.cancel()
        do { _ = try await first.value; XCTFail("frame wait was cancelled") } catch is CancellationError {}
        frame = true
        lease.stateChanged()
        await fulfillment(of: [ready], timeout: 1)
        let active = try await second.value
        XCTAssertTrue(active)
        let stopped = await lease.stop()
        XCTAssertTrue(stopped)
    }

    @MainActor func testEarlyFrameNeedsStartAndCannotReviveAReleasedLease() async throws {
        for release in [false, true] {
            let stream = PasteTestStream()
            stream.delayed = true
            let lease = PasteVisibilityLease { _ in }
            var frame = false
            lease.begin { .init(stream: stream, isReady: { frame }, invalidate: {}) }
            let waiting = Task { try await lease.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 1) }
            for _ in 0..<100 where stream.entrance == nil { await Task.yield() }
            let start = try XCTUnwrap(stream.entrance)
            if release { lease.release() }
            frame = true
            lease.stateChanged()
            XCTAssertFalse(lease.isActive)
            start.resume()
            let active = try await waiting.value
            XCTAssertEqual(active, !release)
            let stopped = await lease.stop()
            XCTAssertTrue(stopped)
            XCTAssertEqual(stream.stops, 1)
        }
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

    @MainActor func testEditorCleanupCanDrainInstalledStartAfterFrameCutoff() async throws {
        let stream = PasteTestStream()
        stream.delayed = true
        var retired = 0
        let visibility = PasteVisibilityLease { _ in retired += 1 }
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        _ = try await BuildNativeKeyboardRoutePass.withEditorVisibility(
            receipt, prepare: { onStart, pending in
                visibility.begin(onStart: onStart) {
                    .init(stream: stream, isReady: { false }, invalidate: {})
                }
                for _ in 0..<100 where stream.entrance == nil { await Task.yield() }
                let start = try XCTUnwrap(stream.entrance)
                try await visibility.stopAfterUnavailable { lease in
                    pending(lease)
                    // Native start returned just after the frame cutoff. The
                    // command still owns this lease during its final cleanup.
                    start.resume()
                }
                return nil
            }, input: {
                receipt.recordAccepted()
                return false
            })
        XCTAssertEqual(receipt.dispatch, "dispatched")
        XCTAssertEqual(receipt.cleanup, "complete")
        XCTAssertEqual(receipt.acceptedCount, 1)
        XCTAssertEqual(stream.starts, 1)
        XCTAssertEqual(stream.stops, 1)
        XCTAssertEqual(retired, 1)
        XCTAssertFalse(visibility.isActive)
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

    @MainActor func testUserStopAfterVisibilityCutoffReachesOnlyThePendingLocalStart() async throws {
        let code = SCStreamError.Code.userStopped.rawValue
        for (domain, notify) in [(SCStreamErrorDomain, true), ("unrelated", false)] {
            let stream = PasteTestStream()
            stream.delayed = true
            stream.startError = NSError(domain: domain, code: code)
            let sharing = WindowSharing()
            var stopped = 0
            sharing.onUserStop = { stopped += 1 }
            let ended = expectation(description: "start rejected")
            let lease = PasteVisibilityLease { _ in ended.fulfill() }
            lease.begin(stopped: { error in
                lease.streamEnded(error)
                await sharing.previewInterrupted(error as NSError)
            }) { .init(stream: stream, isReady: { false }, invalidate: {}) }
            for _ in 0..<100 where stream.entrance == nil { await Task.yield() }
            let reply = try XCTUnwrap(stream.entrance)
            let confirmed = await lease.stop()
            XCTAssertFalse(confirmed)
            reply.resume()
            await fulfillment(of: [ended], timeout: 1)
            XCTAssertEqual(stopped, notify ? 1 : 0)
            XCTAssertEqual(stream.stops, 0)
        }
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

    @MainActor func testFirstFrameCanPrecedeTheRendererValueAndCancellationStillStopsIt() async throws {
        for cancelled in [false, true] {
            let stream = PasteTestStream()
            let lease = PasteVisibilityLease { _ in }
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var samples = 0
            do {
                _ = try await BuildNativeKeyboardRoutePass.withEditorVisibility(
                    receipt, prepare: { onStart, _ in
                        lease.begin(onStart: onStart) {
                            .init(stream: stream, isReady: { true }, invalidate: {})
                        }
                        let ready = try await lease.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 0.2)
                        XCTAssertTrue(ready)
                        return lease
                    }, observe: { active in
                        XCTAssertTrue(active.isActive)
                        XCTAssertEqual(receipt.dispatch, "dispatched")
                        samples += 1
                        if cancelled { throw CancellationError() }
                    }, input: {
                        receipt.recordAccepted()
                        return false
                    })
                XCTAssertFalse(cancelled)
            } catch is CancellationError {
                XCTAssertTrue(cancelled)
            }
            XCTAssertEqual(samples, 1)
            XCTAssertEqual(stream.stops, 1)
            XCTAssertEqual(receipt.acceptedCount, 1)
            XCTAssertEqual(receipt.dispatch, "dispatched")
        }
    }

    @MainActor func testPasteVisibilityCannotMaskFailedHandbackOrEraseAnOwnershipWarning() async throws {
        for status in ["failed", "unknown", "ownershipLost"] {
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            let stream = PasteTestStream()
            stream.failsStop = status == "failed"
            let lease = PasteVisibilityLease { _ in }
            var attempts = 0
            _ = try await BuildNativeKeyboardRoutePass.withEditorVisibility(
                receipt, prepare: { onStart, _ in
                    attempts += 1
                    lease.begin(onStart: onStart) { .init(stream: stream, isReady: { true }, invalidate: {}) }
                    let ready = try await lease.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 0.2)
                    XCTAssertTrue(ready)
                    return lease
                }, input: {
                    receipt.recordAccepted()
                    switch status {
                    case "failed": receipt.recordClipboardRestore(.failed, mainKeyPosted: true)
                    case "unknown": receipt.recordCleanupUnknown()
                    default: receipt.recordClipboardRestore(.ownershipLost, mainKeyPosted: true)
                    }
                    return false
                })
            stream.failsStop = false
            let stopped = await lease.stop()
            XCTAssertTrue(stopped)
            XCTAssertEqual(receipt.dispatch, "dispatched")
            let detail = try XCTUnwrap(receipt.wire["detail"] as? String)
            if status == "ownershipLost" {
                XCTAssertEqual(attempts, 1)
                XCTAssertTrue(receipt.clipboardOwnershipLost)
                XCTAssertTrue(detail.contains("different content"))
                XCTAssertEqual(receipt.confirmation, "unavailable")
            } else {
                XCTAssertEqual(attempts, 0)
                XCTAssertEqual(receipt.cleanup, status)
                XCTAssertFalse(receipt.succeeded)
                if status == "failed" {
                    XCTAssertEqual(receipt.errorCode, .executionUnknown)
                    XCTAssertTrue(detail.contains("Clipboard restoration failed."))
                }
            }
        }
    }

    @MainActor func testCompletedEditorDispatchRetainsUnconfirmedVisibilityCleanup() async throws {
        for cancelled in [false, true] {
            let stream = PasteTestStream()
            stream.failsStop = true
            var retired = 0
            let visibility = PasteVisibilityLease { _ in retired += 1 }
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            do {
                _ = try await BuildNativeKeyboardRoutePass.withEditorVisibility(
                    receipt, prepare: { onStart, pending in
                        visibility.begin(onStart: onStart) {
                            .init(stream: stream, isReady: { true }, invalidate: {})
                        }
                        let ready = try await visibility.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 0.2)
                        XCTAssertTrue(ready)
                        if cancelled {
                            pending(visibility)
                            throw CancellationError()
                        }
                        return visibility
                    }, input: {
                        receipt.recordAccepted()
                        return false
                    })
                XCTAssertFalse(cancelled)
            } catch is CancellationError {
                XCTAssertTrue(cancelled)
                receipt.recordFailure(CancellationError())
            }
            XCTAssertEqual(receipt.dispatch, "dispatched")
            XCTAssertEqual(receipt.cleanup, "unknown")
            XCTAssertFalse(receipt.succeeded)
            XCTAssertEqual(receipt.preparation.count, 1)
            XCTAssertEqual(stream.stops, 1)
            XCTAssertEqual(retired, 0)
            stream.failsStop = false
            let stopped = await visibility.stop()
            XCTAssertTrue(stopped)
            XCTAssertEqual(retired, 1)
            XCTAssertEqual(receipt.acceptedCount, 1)
        }
    }

    @MainActor func testOnlyTheOwnedAlreadyStoppedReplyConfirmsReadCleanup() async throws {
        let alreadyStopped = SCStreamError.Code.attemptToStopStreamState.rawValue
        for (domain, code, complete) in [
            (SCStreamErrorDomain, alreadyStopped, true),
            ("another.provider", alreadyStopped, false),
            (SCStreamErrorDomain, SCStreamError.Code.userStopped.rawValue, false)
        ] {
            let stream = PasteTestStream()
            stream.stopError = NSError(domain: domain, code: code)
            var ended = 0
            let visibility = PasteVisibilityLease { _ in ended += 1 }
            visibility.begin { .init(stream: stream, isReady: { true }, invalidate: {}) }
            let ready = try await visibility.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 0.3)
            XCTAssertTrue(ready)
            let intent = try NativeIntent(["kind": "read", "parameters": [:]], mode: "read")
            let op = NativeOperation(timeoutMs: 1000, writable: false, intent: intent, target: [:],
                                     release: {}, cancelActive: {})
            op.observationVisibility = visibility
            let reply = try await NativeResourceScope.finish(["operation": op.token], operation: { _ in op }, onEffect: {})
            XCTAssertEqual(reply["cleanup"] as? String, complete ? "complete" : "unknown")
            XCTAssertEqual(ended, complete ? 1 : 0)
            XCTAssertEqual(stream.stops, 1)
            stream.stopError = nil
            let stopped = await visibility.stop()
            XCTAssertTrue(stopped)
            XCTAssertEqual(ended, 1)
            XCTAssertEqual(stream.stops, complete ? 1 : 2)
        }
    }

    @MainActor func testRemoteStopNeedsTheSubscriptionReplyEvenForAnAlreadyStoppedError() async throws {
        let stream = PasteTestStream()
        stream.stopError = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.attemptToStopStreamState.rawValue)
        var ended = 0
        let visibility = PasteVisibilityLease { _ in ended += 1 }
        visibility.begin {
            .init(stream: stream, isReady: { true }, invalidate: {}, owner: .service(startUnconfirmed: { false }))
        }
        let ready = try await visibility.waitForFrame(until: ProcessInfo.processInfo.systemUptime + 0.3)
        XCTAssertTrue(ready)
        let first = await visibility.stop()
        XCTAssertFalse(first)
        XCTAssertEqual(ended, 0)
        stream.stopError = nil
        let second = await visibility.stop()
        XCTAssertTrue(second)
        XCTAssertEqual(ended, 1)
        XCTAssertEqual(stream.stops, 2)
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

    @MainActor func testTransparentPointerAndRealPreviewAboveTheSameWindow() {
        let frame = CGRect(x: 128, y: 108, width: 1060, height: 808)
        func row(_ id: Int, _ pid: Int, title: String = "") -> [String: Any] {
            [kCGWindowNumber as String: id, kCGWindowOwnerPID as String: pid, kCGWindowLayer as String: 0,
             kCGWindowBounds as String: frame.dictionaryRepresentation, kCGWindowAlpha as String: 1,
             kCGWindowName as String: title]
        }
        let original = row(7615, 10779)
        let marker = row(7632, 10807, title: NativeDesktopDecoration.windowTitle)
        let otherMarker = row(7642, 10817, title: NativeDesktopDecoration.windowTitle)
        let preview = row(7633, 10807)
        func covered(_ rows: [[String: Any]]) -> Bool {
            PasteVisibilityCapture.hasOpaqueCover(rows, window: 7615, owner: 10779, frame: frame) { candidate in
                [7632, 7642].contains(candidate[kCGWindowNumber as String] as? Int ?? -1)
            }
        }
        XCTAssertFalse(covered([marker, original]))
        XCTAssertFalse(covered([marker, otherMarker, original]))
        XCTAssertTrue(covered([marker, preview, original]), "a real panel in the same process still covers")
        XCTAssertTrue(covered([row(7001, 10817, title: NativeDesktopDecoration.windowTitle), original]),
                      "a title alone cannot exempt a window")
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

        let (left, right) = complete.divided(atDistance: 55, from: .minXEdge)
        let (upper, lower) = right.divided(atDistance: 45, from: .minYEdge)
        let a = row(17, 51, left), b = row(18, 51, right)
        XCTAssertTrue(covered([a, b, original]))
        XCTAssertTrue(covered([b, row(19, 52, left.offsetBy(dx: 1, dy: 0)), original]))
        XCTAssertTrue(covered([row(19, 52, upper), a, row(20, 51, lower), original]))
        XCTAssertFalse(covered([a, original, b]))
        XCTAssertFalse(covered([a, row(18, 34, right), original]))
        XCTAssertFalse(covered([a, row(18, 51, right, alpha: 0.99), original]))
        XCTAssertFalse(covered([a, b, row(12, 34, target.offsetBy(dx: 1, dy: 0))]))
        let gap = row(19, 52, right.offsetBy(dx: 1, dy: 0))
        XCTAssertFalse(covered([a, gap, original]))
        XCTAssertFalse(covered([a, row(21, 51, left), gap, original]), "overlap cannot pay for a gap")
        XCTAssertFalse(covered([a, row(19, 51, upper), row(20, 51, lower.offsetBy(dx: 0, dy: 0.25)), original]))
        let decoration = row(22, 61, CGRect(x: 58, y: 8, width: 1, height: 80))
        XCTAssertFalse(PasteVisibilityCapture.hasOpaqueCover(
            [decoration, a, gap, original], window: 12, owner: 34, frame: target,
            isDecoration: { ($0[kCGWindowNumber as String] as? Int) == 22 }))
    }
}
