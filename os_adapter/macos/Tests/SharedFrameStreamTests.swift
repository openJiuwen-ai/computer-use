// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Darwin
import XCTest
@testable import ComputerUseDriver

@MainActor final class SharedFrameStreamTests: XCTestCase {
    func testDistinctDesktopFiltersUseDistinctProducers() {
        let plain = FrameStreamTarget.Key(process: nil, id: 1, kind: "desktop", width: 48, height: 32, crop: nil)
        var first = plain
        first.passiveWindow = "123:4"
        var second = first
        second.passiveWindow = "456:4"
        XCTAssertEqual(Set([plain, first, second, first]).count, 3)
    }

    func testStopUnknownSubscriptionIsIdempotentWithoutRecordingPermission() async throws {
        let peer = CaptureServiceSession { _ in }
        let request = ["action": "stop", "subscription": "abandoned"]
        for _ in 0..<2 {
            let response = try await peer.call("frame.stream", request)
            XCTAssertEqual(response["stopped"] as? Bool, false)
        }
        _ = await peer.close()
    }

    func testPartialOrStaleIdentitiesCannotFallBackToSelectionByName() throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let number = CGWindowID(42)
        var params: [String: Any] = ["selector": "ambiguous", "pid": process.pid]
        XCTAssertThrowsError(try FrameStreamTarget.exact(params))
        params["windowId"] = number
        params["incarnation"] = "old"
        XCTAssertThrowsError(try FrameStreamTarget.exact(params))
        params["incarnation"] = process.incarnation
        let match = try XCTUnwrap(FrameStreamTarget.exact(params))
        XCTAssertEqual(match.0, process)
        XCTAssertEqual(match.1, number)
        params.removeValue(forKey: "pid")
        XCTAssertThrowsError(try FrameStreamTarget.exact(params))
    }

    func testGeometryRenewalRequiresTheOriginalWindowBeyondARetainedDescription() throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let number = CGWindowID.max
        let directory = NativeDirectory(state: NativeDesktopState(), session: "resize")
        var params: [String: Any] = ["pid": process.pid, "windowId": number, "incarnation": process.incarnation]
        XCTAssertThrowsError(try FrameStreamTarget.bind(&params, directory: directory, direct: { _ in [] },
            declared: { _, _, _ in throw DriverError("not confirmed", code: .observationIncomplete) }))
        var declared = false
        try FrameStreamTarget.bind(&params, directory: directory, direct: { _ in [] }, declared: { pid, id, _ in
            XCTAssertEqual(pid, process.pid)
            XCTAssertEqual(id, number)
            declared = true
        })
        XCTAssertTrue(declared)
        let offscreen = [kCGWindowNumber as String: NSNumber(value: number),
                         kCGWindowOwnerPID as String: NSNumber(value: process.pid)]
        try FrameStreamTarget.bind(&params, directory: directory, direct: { _ in [offscreen] },
                                   declared: { _, _, _ in XCTFail("offscreen windows need no AX declaration") })
        params.removeValue(forKey: "incarnation")
        try FrameStreamTarget.bind(&params, directory: directory, direct: { _ in XCTFail("initial binding"); return nil })
    }

    func testRegionIsClippedToOnlyTheAuthorizedIntersection() throws {
        let partial = ["x": -4, "y": 9, "width": 8, "height": 8]
        let clipped = try XCTUnwrap(FrameStreamTarget.region(partial, width: 16, height: 10))
        XCTAssertEqual(clipped, CGRect(x: 0, y: 9, width: 4, height: 1))
        let outside = ["x": -8, "y": 9, "width": 8, "height": 8]
        XCTAssertThrowsError(try FrameStreamTarget.region(outside, width: 16, height: 10))
        XCTAssertThrowsError(try FrameStreamTarget.region(["x": 0], width: 16, height: 10))
    }

    func testStoppingAClosedWindowProbeDoesNotCancelTheReader() async throws {
        let stopped = Task<Void, Error> { throw CancellationError() }
        do {
            try await FrameStreamProducer.waitForProbe(stopped) { false }
        } catch {
            XCTFail("producer retirement escaped as cancellation of an active reader")
        }
        do {
            try await FrameStreamProducer.waitForProbe(stopped) { true }
            XCTFail("a live producer must propagate cancellation")
        } catch is CancellationError {}
        let caller = Task { @MainActor in
            withUnsafeCurrentTask { $0?.cancel() }
            try await FrameStreamProducer.waitForProbe(stopped) { false }
        }
        do {
            try await caller.value
            XCTFail("explicit caller cancellation must survive producer retirement")
        } catch is CancellationError {}
    }

    func testShortReaderLeavesTimeToReturnWhileTheSharedProbeIsStillRunning() async throws {
        var delivered = false
        let probe = try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime + 0.060) {
            let probe = FrameStreamProducer.startProbe {
                try await Task.sleep(for: .milliseconds(125))
                try RequestDiagnostics.checkCancellation()
                delivered = true
            }
            try await FrameStreamProducer.waitForProbe(probe) { true }
            XCTAssertFalse(delivered)
            XCTAssertFalse(probe.isCancelled)
            return probe
        }
        try await FrameStreamProducer.waitForProbe(probe) { true }
        XCTAssertTrue(delivered)
    }

    func testDisplayTimeMapsToMonotonicNanoseconds() {
        let before = DispatchTime.now().uptimeNanoseconds
        let display = FrameStreamProducer.nanoseconds(mach_absolute_time())
        let after = DispatchTime.now().uptimeNanoseconds
        XCTAssertTrue(before <= display && display <= after)
    }

    func testDisconnectAndRevokeInvalidateOnlyTheAffectedMappedReaders() throws {
        let driver = FrameStreamHost(), other = FrameStreamHost()
        let first = try driver.readers.reserve("first")
        let local = try driver.readers.reserve("local")
        let peer = try other.readers.reserve("peer")
        let socket = Darwin.socket(AF_UNIX, SOCK_STREAM, 0)
        XCTAssertTrue(socket >= 0)
        let wire = CaptureWire(socket)
        first.connection = wire
        peer.connection = wire
        let views = try [first, local, peer].map { page in
            let view = try XCTUnwrap(mmap(nil, 8, PROT_READ, MAP_SHARED, page.fd, 0))
            XCTAssertTrue(view != MAP_FAILED)
            XCTAssertEqual(view.load(fromByteOffset: 4, as: pid_t.self), getpid())
            return view
        }
        defer { for view in views { munmap(view, 8) } }
        func states() -> [UInt8] { views.map { $0.load(as: UInt8.self) } }
        XCTAssertEqual(states(), [1, 1, 1])
        driver.readers.disconnected()
        XCTAssertEqual(states(), [0, 1, 1])
        driver.revoke()
        XCTAssertEqual(states(), [0, 0, 1])
        other.readers.release("peer")
        XCTAssertEqual(states(), [0, 0, 0])
        let next = try other.readers.reserve("peer")
        XCTAssertFalse(next.name == peer.name)
        other.readers.release("peer")
    }
}
