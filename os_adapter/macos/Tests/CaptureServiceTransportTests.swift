// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Darwin
import Foundation
import XCTest
@testable import ComputerUseDriver

final class CaptureServiceTransportTests: XCTestCase {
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
                gotRead.fulfill()
            } else if method == "session.close" {
                XCTAssertNil(frame["collectionDeadline"])
                peer.send(try! JSONSerialization.data(withJSONObject: ["id": id, "value": ["windows": [19]]]))
                gotClose.fulfill()
            }
        } disconnected: {}
        try channel.opened(fds[0])
        try await RequestDiagnostics.$id.withValue(17) {
            try await RequestDiagnostics.$deadline.withValue(deadline) {
                try await RequestDiagnostics.$observationBudget.withValue(ObservationBudget(collectionDeadline: cutoff)) {
                    do { _ = try await channel.call("desktop.pixels", [:]); XCTFail("expected soft cutoff") }
                    catch is ObservationBudgetExceeded {}
                    let closedWindows = try await channel.closeSession()
                    XCTAssertEqual(closedWindows, [19])
                }
            }
        }
        await fulfillment(of: [gotRead, gotClose], timeout: 1)
        peer.stop()
    }
}
