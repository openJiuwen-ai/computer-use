// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Darwin
import Foundation
import XCTest
@testable import ComputerUseDriver

final class CaptureServiceTransportTests: XCTestCase {
    @MainActor func testOnlyTheRequestedVisibilityStreamSignalsItsFirstFrame() async throws {
        try await checkVisibilityStream(disconnectBeforeFrame: false)
    }

    @MainActor func testDisconnectedVisibilityServiceEndsFrameWaitWithoutConfirmingStop() async throws {
        try await checkVisibilityStream(disconnectBeforeFrame: true)
    }

    @MainActor private func checkVisibilityStream(disconnectBeforeFrame: Bool) async throws {
        var fds = [Int32](repeating: -1, count: 2)
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &fds), 0)
        let channel = CaptureServiceChannel()
        let wire = try channel.opened(fds[0]), peer = CaptureWire(fds[1])
        defer { wire.stop(); peer.stop() }
        var subscription: String?
        peer.start { data in
            guard let frame = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
                let id = frame["id"] as? Int else { return }
            var value = [String: Bool]()
            switch frame["method"] as? String {
            case "paste.prepare": value["prepared"] = true
            case "paste.start":
                subscription = (frame["params"] as? [String: Any])?["id"] as? String
                value["started"] = true
            case "paste.stop": break
            default: XCTFail("Unexpected method")
            }
            peer.send(try! JSONSerialization.data(withJSONObject: ["id": id, "value": value]))
        } disconnected: {}
        let owner = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let window = WindowGeometry.WindowMapping(id: 19, pid: owner.pid,
            frame: CGRect(x: 0, y: 0, width: 12, height: 12), title: nil, width: 12, height: 12)
        let started = expectation(description: "stream started")
        let lease = PasteVisibilityLease(onEvent: { kind, _ in
            if kind == "paste_visibility_started" { started.fulfill() }
        }) { _ in }
        let deadline = ProcessInfo.processInfo.systemUptime + 3
        var changes = 0
        lease.begin { [weak lease] in
            try await RemotePasteVisibilityStream.source(
                window, owner: owner, deadline: deadline, channel: channel,
                onChange: { changes += 1; lease?.stateChanged() }, stopped: { _ in })
        }
        await fulfillment(of: [started], timeout: 1)
        XCTAssertFalse(lease.isActive)
        if disconnectBeforeFrame {
            let finished = expectation(description: "connection loss ends the wait before the frame deadline")
            let wait = Task {
                defer { finished.fulfill() }
                do {
                    _ = try await lease.waitForFrame(until: deadline)
                    XCTFail("a lost connection should report the stream failure")
                } catch is CaptureConnectionLost {}
            }
            await Task.yield()
            peer.stop()
            await fulfillment(of: [finished], timeout: 1)
            try await wait.value
            XCTAssertEqual(changes, 1)
            XCTAssertFalse(lease.isActive)
            let clean = await lease.stop()
            XCTAssertFalse(clean, "disconnection cannot confirm that the service stopped its stream")
            return
        }
        for key in ["different", try XCTUnwrap(subscription)] {
            peer.send(try JSONSerialization.data(withJSONObject: ["event": ["kind": "paste.frame", "id": key]]))
        }
        let active = try await lease.waitForFrame(until: deadline)
        XCTAssertTrue(active)
        XCTAssertEqual(changes, 1)
        let clean = await lease.stop()
        XCTAssertTrue(clean)
    }

    @MainActor func testCaptureServiceUsesTheInstalledExecutable() throws {
        let current = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let endpoint = try CaptureEndpoint()
        XCTAssertEqual(endpoint.executable.path, URL(fileURLWithPath: current.executable).resolvingSymlinksInPath().path)
        XCTAssertEqual(endpoint.socketPath, try CaptureEndpoint().socketPath)
    }

    @MainActor func testRetiredVisibilityLeaseCannotSendToAReplacementService() async throws {
        let channel = CaptureServiceChannel()
        var first = [Int32](repeating: -1, count: 2), second = first
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &first), 0)
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &second), 0)
        defer { close(first[1]); close(second[1]) }
        let old = try channel.opened(first[0])
        let new = try channel.opened(second[0])
        defer { old.stop(); new.stop() }
        do {
            _ = try await channel.call("paste.stop", ["id": UUID().uuidString], on: old)
            XCTFail("A retired subscription reached another service")
        } catch is CaptureConnectionLost {}
    }

    @MainActor func testOptionalPreparationCanExpireWhileTheInputBudgetRemains() async throws {
        let channel = CaptureServiceChannel()
        let past = ProcessInfo.processInfo.systemUptime - 1
        let connection = try await channel.connectionForPreparation(until: past)
        XCTAssertNil(connection)
        do {
            _ = try await RequestDiagnostics.$deadline.withValue(past) {
                try await channel.connectionForPreparation(until: past)
            }
            XCTFail("An expired input request continued")
        } catch is RequestDeadlineExceeded {}
    }

    @MainActor func testUnansweredPreparationDoesNotLeaveInputCleanupPending() async throws {
        var fds = [Int32](repeating: -1, count: 2)
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &fds), 0)
        let channel = CaptureServiceChannel()
        let wire = try channel.opened(fds[0])
        let peer = CaptureWire(fds[1])
        var methods = [String]()
        peer.start { data in
            if let frame = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
               let method = frame["method"] as? String { methods.append(method) }
        } disconnected: {}
        defer { wire.stop(); peer.stop() }
        let identity = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let window = WindowGeometry.WindowMapping(id: 19, pid: identity.pid,
            frame: CGRect(x: 0, y: 0, width: 12, height: 12), title: nil, width: 12, height: 12)
        let lease = PasteVisibilityLease { _ in }
        let cutoff = ProcessInfo.processInfo.systemUptime + 0.15
        lease.begin {
            try await RemotePasteVisibilityStream.source(window, owner: identity, deadline: cutoff, channel: channel) { _ in }
        }
        let hasFrame = try await lease.waitForFrame(until: cutoff)
        XCTAssertFalse(hasFrame)
        let clean = await lease.stop()
        XCTAssertTrue(clean, "A query cannot start a stream without a subsequent start request")
        XCTAssertEqual(methods, ["paste.prepare"])
    }

    @MainActor func testSubmittedStartNeedsItsOwnStopEvenIfTheReplyArrivesAfterRelease() async throws {
        var fds = [Int32](repeating: -1, count: 2)
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &fds), 0)
        let channel = CaptureServiceChannel()
        let wire = try channel.opened(fds[0]), peer = CaptureWire(fds[1])
        defer { wire.stop(); peer.stop() }
        var startID: Int?
        var stopID: Int?
        let startSent = expectation(description: "start submitted")
        let stopSent = expectation(description: "late start is drained")
        peer.start { data in
            guard let frame = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
                  let id = frame["id"] as? Int else { return }
            switch frame["method"] as? String {
            case "paste.prepare":
                peer.send(try! JSONSerialization.data(withJSONObject: ["id": id, "value": ["prepared": true]]))
            case "paste.start": startID = id; startSent.fulfill()
            case "paste.stop": stopID = id; stopSent.fulfill()
            default: XCTFail("Unexpected method")
            }
        } disconnected: {}
        let owner = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let window = WindowGeometry.WindowMapping(id: 19, pid: owner.pid,
            frame: CGRect(x: 0, y: 0, width: 12, height: 12), title: nil, width: 12, height: 12)
        let released = expectation(description: "confirmed native stop")
        let lease = PasteVisibilityLease { _ in released.fulfill() }
        lease.begin {
            try await RemotePasteVisibilityStream.source(window, owner: owner, deadline: ProcessInfo.processInfo.systemUptime + 2,
                                                         channel: channel) { _ in }
        }
        await fulfillment(of: [startSent], timeout: 1)
        let stoppedWhileStarting = await lease.stop()
        XCTAssertFalse(stoppedWhileStarting)
        peer.send(try JSONSerialization.data(withJSONObject: ["id": try XCTUnwrap(startID), "value": ["started": true]]))
        await fulfillment(of: [stopSent], timeout: 1)
        let stoppedWithoutReceipt = await lease.stop()
        XCTAssertFalse(stoppedWithoutReceipt)
        peer.send(try JSONSerialization.data(withJSONObject: ["id": try XCTUnwrap(stopID), "value": [:]]))
        await fulfillment(of: [released], timeout: 1)
        let stopped = await lease.stop()
        XCTAssertTrue(stopped)
    }

    @MainActor func testUnresponsiveMediaDoesNotConsumeExecutionDriverExitGrace() async throws {
        var fds = [Int32](repeating: -1, count: 2)
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &fds), 0)
        defer { close(fds[1]) }
        let channel = CaptureServiceChannel()
        try channel.opened(fds[0])
        let start = ContinuousClock.now
        await channel.closeSession()
        XCTAssertLessThan(start.duration(to: .now), .milliseconds(500))
    }

    @MainActor func testLiveWindowIDsRemainAvailableWhenTheirServiceCannotAcknowledgeStop() async throws {
        var fds = [Int32](repeating: -1, count: 2)
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &fds), 0)
        let channel = CaptureServiceChannel(), peer = CaptureWire(fds[1])
        let requested = expectation(description: "window stream stop requested")
        peer.start { data in
            let frame = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
            if frame?["method"] as? String == "session.close" { requested.fulfill() }
        } disconnected: {}
        defer { peer.stop() }
        try channel.opened(fds[0])
        let windowsChanged = expectation(description: "window streams tracked")
        windowsChanged.expectedFulfillmentCount = 3
        channel.observe("sharing.window", owner: self) { _ in windowsChanged.fulfill() }
        for (id, started) in [(19, true), (20, true), (20, false)] {
            peer.send(try JSONSerialization.data(withJSONObject: ["event": ["kind": "sharing.window", "id": id, "started": started]]))
        }
        await fulfillment(of: [windowsChanged], timeout: 1)
        XCTAssertEqual(channel.startedWindowIDs, [19])
        let start = ContinuousClock.now
        await channel.closeSession()
        XCTAssertLessThan(start.duration(to: .now), .milliseconds(500))
        await fulfillment(of: [requested], timeout: 1)
    }

    @MainActor func testDisconnectedCaptureCanEndTheExecutionSessionNormally() async throws {
        var fds = [Int32](repeating: -1, count: 2)
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &fds), 0)
        let channel = CaptureServiceChannel()
        let gone = expectation(description: "media disconnected")
        channel.observe("disconnected", owner: self) { _ in gone.fulfill() }
        try channel.opened(fds[0])
        close(fds[1])
        await fulfillment(of: [gone], timeout: 1)
        await channel.closeSession()
    }

    func testScopeAndRetryErrorsSurviveMediaTransport() {
        let pending = CaptureServiceFailure.decode(CaptureServiceFailure.encode(WindowCapturePending(description: "layout changed")))
        XCTAssertTrue(pending is WindowCapturePending)
        let denied = DriverError("capture denied", code: .desktopUnavailable, captureAccessUnavailable: true)
        let restored = CaptureServiceFailure.decode(CaptureServiceFailure.encode(denied)) as? DriverError
        XCTAssertEqual(restored?.code, .desktopUnavailable)
        XCTAssertEqual(restored?.captureAccessUnavailable, true)
    }

    @MainActor func testDisconnectEndsOnlyThatMediaConnection() async throws {
        var fds = [Int32](repeating: -1, count: 2)
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &fds), 0)
        let first = CaptureWire(fds[0])
        let second = CaptureWire(fds[1])
        let frame = expectation(description: "frame delivered")
        let ended = expectation(description: "peer disconnected")
        second.start { data in
            XCTAssertEqual(data, Data(repeating: 17, count: 150_000))
            frame.fulfill()
        } disconnected: { ended.fulfill() }
        first.send(Data(repeating: 17, count: 150_000))
        await fulfillment(of: [frame], timeout: 3)
        first.stop()
        await fulfillment(of: [ended], timeout: 3)
    }

    @MainActor func testUnconsumedOutputHasABoundPerConnection() async {
        var fds = [Int32](repeating: -1, count: 2)
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &fds), 0)
        let sender = CaptureWire(fds[0], queueLimit: 16)
        let receiver = CaptureWire(fds[1])
        let closed = expectation(description: "reader disconnected")
        receiver.start { _ in XCTFail("oversized frame delivered") } disconnected: { closed.fulfill() }
        sender.send(Data(repeating: 0, count: 16))
        await fulfillment(of: [closed], timeout: 3)
    }

    @MainActor func testOneStartupCallerCanExpireOrCancelWhileAnotherGetsTheConnection() async throws {
        var fds = [Int32](repeating: -1, count: 2)
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &fds), 0)
        defer { close(fds[1]) }
        let wire = CaptureWire(fds[0])
        let now = ProcessInfo.processInfo.systemUptime
        let startup = Task { @MainActor in
            try await Task.sleep(for: .milliseconds(120))
            return wire
        }
        let cancelled = Task { @MainActor in try await CaptureServiceChannel.waitForOpening(startup, until: now + 2) }
        cancelled.cancel()
        do { _ = try await cancelled.value; XCTFail("cancelled waiter acquired the service") } catch is CancellationError {}
        do { _ = try await CaptureServiceChannel.waitForOpening(startup, until: now + 0.03); XCTFail("late connection") }
        catch is RequestDeadlineExceeded {}
        let connected = try await CaptureServiceChannel.waitForOpening(startup, until: now + 2)
        XCTAssertTrue(connected === wire)
    }

    @MainActor func testCollectorRetainsExactCutoffAndReserveForClosingConnectedSession() async throws {
        var fds = [Int32](repeating: -1, count: 2)
        XCTAssertEqual(socketpair(AF_UNIX, SOCK_STREAM, 0, &fds), 0)
        let channel = CaptureServiceChannel()
        let peer = CaptureWire(fds[1])
        let deadline = ProcessInfo.processInfo.systemUptime + 5
        let cutoff = ProcessInfo.processInfo.systemUptime + 0.12
        let gotRead = expectation(description: "read received")
        let gotClose = expectation(description: "session was closed despite expired collection")
        peer.start { data in
            guard let frame = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
                  let method = frame["method"] as? String, let id = frame["id"] as? Int else { return }
            if method == "desktop.pixels" {
                XCTAssertEqual(frame["collectionDeadline"] as? Double, cutoff)
                XCTAssertEqual(frame["deadline"] as? Double, deadline)
                XCTAssertEqual(frame["requestId"] as? Int64, 17)
                peer.send(try! JSONSerialization.data(withJSONObject: [
                    "event": ["kind": "sharing.window", "id": 19, "started": true]
                ]))
                gotRead.fulfill()
            } else if method == "session.close" {
                XCTAssertNil(frame["collectionDeadline"])
                peer.send(try! JSONSerialization.data(withJSONObject: ["id": id, "value": [:]]))
                gotClose.fulfill()
            }
        } disconnected: {}
        try channel.opened(fds[0])
        try await RequestDiagnostics.$id.withValue(17) {
            try await RequestDiagnostics.$deadline.withValue(deadline) {
                try await RequestDiagnostics.$observationBudget.withValue(ObservationBudget(collectionDeadline: cutoff)) {
                    do { _ = try await channel.call("desktop.pixels", [:]); XCTFail("expected soft cutoff") }
                    catch is ObservationBudgetExceeded {}
                    XCTAssertEqual(channel.startedWindowIDs, [19])
                    await channel.closeSession()
                }
            }
        }
        await fulfillment(of: [gotRead, gotClose], timeout: 1)
        peer.stop()
    }
}
