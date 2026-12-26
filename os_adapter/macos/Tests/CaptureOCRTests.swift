// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import Vision
import XCTest

@testable import ComputerUseDriver

/// No Screen Recording permission or OCR model required.
final class CaptureOCRTests: XCTestCase {
    private final class Recognizer: @unchecked Sendable {
        private let lock = NSLock()
        private var count = 0
        private let statuses: [String]
        private let gate: DispatchSemaphore?

        init(_ statuses: [String] = [], gate: DispatchSemaphore? = nil) {
            self.statuses = statuses
            self.gate = gate
        }

        var calls: Int { lock.withLock { count } }

        func recognize(_ data: Data, _ width: Int, _ height: Int, _ metrics: NativeMetrics?) -> [String: Any] {
            let n = lock.withLock { count += 1; return count }
            if n == 1 { _ = gate?.wait(timeout: .now() + 2) }
            let status = n <= statuses.count ? statuses[n - 1] : "complete"
            guard status != "unavailable" else { return ["status": status] }
            return ["status": status, "lines": [["text": String(n), "confidence": 0.375]]]
        }
    }

    @MainActor private func read(
        _ reader: CaptureOCR.Reader, instance: String = "app", root: String = "root", scope: String = "target",
        windowID: UInt32 = 17, x: Double = 0, width: Int = 8, bytes: String = "Ag==", confidence: Bool = true
    ) async throws -> [String: Any] {
        try await reader.read(
            instance: instance, root: root, scope: scope, windowID: windowID,
            frame: CGRect(x: x, y: 0, width: 8, height: 8), base64: bytes, width: width, height: 8,
            includeConfidence: confidence)
    }

    func testNearbyTopsCannotChainTwoRowsIntoAnOrderCycle() {
        // Adjacent pairs fit the same row tolerance. The two outer
        // observations are too far apart to share a row.
        func observation(_ x: Double, _ y: Double) -> VNRecognizedTextObservation {
            VNRecognizedTextObservation(
                boundingBox: CGRect(x: x, y: 1 - y - 0.01, width: 0.03, height: 0.01))
        }
        let a = observation(0.01, 0.108)
        let b = observation(0.15, 0.100)
        let c = observation(0.34, 0.093)
        let d = observation(0.80, 0.108)
        let expected = [b, c, a, d].map(\.boundingBox)
        for input in [[a, b, c, d], [c, b, d, a], [d, a, c, b], [c, a, b, d]] {
            XCTAssertEqual(CaptureOCR.readingOrder(input).map(\.boundingBox), expected)
        }
    }

    @MainActor func testInitialRecognitionCanFinishOnTheSameImageAfterTheWarmLimit() async throws {
        let gate = DispatchSemaphore(value: 0)
        let stub = Recognizer(gate: gate)
        let reader = CaptureOCR.Reader(recognize: stub.recognize)
        DispatchQueue.global().asyncAfter(deadline: .now() + 1.0) { gate.signal() }
        let first = try await read(reader)
        XCTAssertEqual(first["status"] as? String, "complete")
        let repeated = try await read(reader)
        XCTAssertEqual(repeated["status"] as? String, "complete")
        XCTAssertEqual(stub.calls, 1)
    }

    @MainActor func testOnlyIdenticalFrameInThisSessionCanReuseEvidence() async throws {
        let stub = Recognizer(["partial"])
        let reader = CaptureOCR.Reader(recognize: stub.recognize)
        let legacy = try await read(reader, confidence: false)
        let current = try await read(reader)
        XCTAssertNil((legacy["lines"] as? [[String: Any]])?.first?["confidence"])
        XCTAssertEqual((current["lines"] as? [[String: Any]])?.first?["confidence"] as? Double, 0.375)
        XCTAssertEqual(current["status"] as? String, "partial")
        XCTAssertEqual(stub.calls, 1)
        _ = try await read(reader, bytes: "Aw==") // one bit changed
        _ = try await read(reader) // just the latest result
        _ = try await read(reader, width: 16)
        _ = try await read(reader, x: 1, width: 16)
        _ = try await read(reader, windowID: 19, x: 1, width: 16)
        _ = try await read(reader, scope: "child", windowID: 19, x: 1, width: 16)
        _ = try await read(reader, root: "other", scope: "child", windowID: 19, x: 1, width: 16)
        _ = try await read(reader, instance: "other", root: "other", scope: "child", windowID: 19, x: 1, width: 16)
        _ = try await read(CaptureOCR.Reader(recognize: stub.recognize),
                           instance: "other", root: "other", scope: "child", windowID: 19, x: 1, width: 16)
        XCTAssertEqual(stub.calls, 10)
    }

    @MainActor func testReadingAnotherWindowDoesNotEvictAnIdenticalDocument() async throws {
        let stub = Recognizer(["partial"])
        let reader = CaptureOCR.Reader(recognize: stub.recognize)
        let first = try await read(reader, confidence: false)
        _ = try await read(reader, root: "neighbor", windowID: 21)
        _ = try await read(reader, root: "neighbor", windowID: 21, bytes: "Aw==")
        let metrics = NativeMetrics()
        let again = try await RequestDiagnostics.$metrics.withValue(metrics) { try await read(reader) }
        XCTAssertNil((first["lines"] as? [[String: Any]])?.first?["confidence"])
        XCTAssertEqual((again["lines"] as? [[String: Any]])?.first?["text"] as? String, "1")
        XCTAssertEqual((again["lines"] as? [[String: Any]])?.first?["confidence"] as? Double, 0.375)
        XCTAssertEqual(again["status"] as? String, "partial")
        let report = try XCTUnwrap(metrics.finish(method: "capture", status: "ok"))
        XCTAssertEqual((report["counters"] as? [String: Int])?["ocrReuse"], 1)
        XCTAssertEqual(stub.calls, 3)

        // Only two windows fit. Revisiting the first makes the second oldest.
        _ = try await read(reader, windowID: 23)
        _ = try await read(reader)
        XCTAssertEqual(stub.calls, 4)
        _ = try await read(reader, root: "neighbor", windowID: 21, bytes: "Aw==")
        XCTAssertEqual(stub.calls, 5)
    }

    @MainActor func testOtherWindowCannotExtendOrRelaxThePreviousFramesEvidence() async throws {
        let stub = Recognizer()
        let reader = CaptureOCR.Reader(lifetime: 0.2, recognize: stub.recognize)
        _ = try await read(reader)
        _ = try await read(reader, windowID: 21)
        _ = try await read(reader, x: 1)
        _ = try await read(reader)
        XCTAssertEqual(stub.calls, 4) // moving back cannot retrieve the previous geometry
        try await Task.sleep(for: .milliseconds(120))
        _ = try await read(reader, windowID: 21)
        XCTAssertEqual(stub.calls, 4)
        try await Task.sleep(for: .milliseconds(120))
        _ = try await read(reader, windowID: 21)
        _ = try await read(reader)
        XCTAssertEqual(stub.calls, 5)
    }

    @MainActor func testInvalidDataAndUnavailableResultDoNotPoisonNextAttempt() async throws {
        let stub = Recognizer(["unavailable"])
        let reader = CaptureOCR.Reader(recognize: stub.recognize)
        let invalid = try await read(reader, bytes: "?")
        let failed = try await read(reader)
        let successful = try await read(reader)
        _ = try await read(reader)
        XCTAssertEqual(invalid["status"] as? String, "unavailable")
        XCTAssertEqual(failed["status"] as? String, "unavailable")
        XCTAssertEqual(successful["status"] as? String, "complete")
        XCTAssertEqual(stub.calls, 2)
    }

    @MainActor func testTimeoutRemainsUnavailableButNextReadCanJoinSameRecognition() async throws {
        let gate = DispatchSemaphore(value: 0)
        let stub = Recognizer(gate: gate)
        let reader = CaptureOCR.Reader(budget: 0.15, recognize: stub.recognize)
        let metrics = NativeMetrics()
        let first = try await RequestDiagnostics.$metrics.withValue(metrics) { try await read(reader) }
        DispatchQueue.global().asyncAfter(deadline: .now() + 0.03) { gate.signal() }
        let second = try await RequestDiagnostics.$metrics.withValue(metrics) { try await read(reader) }
        _ = try await RequestDiagnostics.$metrics.withValue(metrics) { try await read(reader) }
        XCTAssertEqual(first["status"] as? String, "unavailable")
        XCTAssertEqual(second["status"] as? String, "complete")
        XCTAssertEqual(stub.calls, 1)
        let counters = metrics.finish(method: "capture", status: "ok")?["counters"] as? [String: Int]
        XCTAssertEqual(counters?["ocrRecognition"], 1)
        XCTAssertEqual(counters?["ocrTimeout"], 1)
        XCTAssertEqual(counters?["ocrJoined"], 1)
        XCTAssertEqual(counters?["ocrReuse"], 1)
    }

    private final class PixelProbe: @unchecked Sendable {
        private let lock = NSLock()
        private var releases = 0
        var released: Int { lock.withLock { releases } }

        func decode(_ source: String) -> Data? {
            guard let input = Data(base64Encoded: source) else { return nil }
            let bytes = UnsafeMutablePointer<UInt8>.allocate(capacity: input.count)
            input.copyBytes(to: bytes, count: input.count)
            return Data(bytesNoCopy: bytes, count: input.count, deallocator: .custom { [self] buffer, _ in
                buffer.assumingMemoryBound(to: UInt8.self).deallocate()
                lock.withLock { releases += 1 }
            })
        }
    }

    @MainActor func testJoinReleasesItsDecodedCopyBeforeRecognitionAndSurvivesOriginalCallerCancellation() async throws {
        let gate = DispatchSemaphore(value: 0)
        let stub = Recognizer(gate: gate)
        let probe = PixelProbe()
        let reader = CaptureOCR.Reader(budget: 2, decode: probe.decode, recognize: stub.recognize)
        let frame = Data(repeating: 3, count: 4096).base64EncodedString()
        let first = Task { @MainActor in _ = try await read(reader, bytes: frame) }
        let started = ContinuousClock.now + .milliseconds(400)
        while stub.calls == 0, ContinuousClock.now < started { try await Task.sleep(for: .milliseconds(1)) }
        XCTAssertEqual(stub.calls, 1)
        let second = Task { @MainActor in try await read(reader, bytes: frame)["status"] as? String }
        let joined = ContinuousClock.now + .milliseconds(400)
        while probe.released == 0, ContinuousClock.now < joined { try await Task.sleep(for: .milliseconds(1)) }
        XCTAssertEqual(probe.released, 1)
        first.cancel()
        do {
            try await first.value
            XCTFail("Cancellation should be reported")
        } catch is CancellationError {}
        gate.signal()
        let result = try await second.value
        XCTAssertEqual(result, "complete")
        XCTAssertEqual(stub.calls, 1)
    }

    @MainActor func testSupersededQueuedFramesReleasePixelsAndCannotReplaceNewerEvidence() async throws {
        let gate = DispatchSemaphore(value: 0)
        let stub = Recognizer(gate: gate)
        let reader = CaptureOCR.Reader(budget: 0.10, recognize: stub.recognize)
        let metrics = NativeMetrics()
        for x in [0.0, 1.0, 2.0] {
            let value = try await RequestDiagnostics.$metrics.withValue(metrics) { try await read(reader, x: x) }
            XCTAssertEqual(value["status"] as? String, "unavailable")
            XCTAssertTrue((value["reason"] as? String)?.contains("100 ms") == true)
        }
        XCTAssertEqual(stub.calls, 1)
        let report = try XCTUnwrap(metrics.finish(method: "capture", status: "ok"))
        let counters = report["counters"] as? [String: Int]
        XCTAssertEqual(counters?["ocrInitialRecognition"], 1)
        XCTAssertEqual(counters?["ocrRecognition"], 3)
        XCTAssertEqual(counters?["ocrTimeout"], 3)
        XCTAssertEqual(counters?["ocrQueueTimeout"], 2)
        let phases = report["phases"] as? [String: [String: Any]]
        XCTAssertEqual(phases?["captureOCRPrepare"]?["count"] as? Int, 3)
        XCTAssertEqual(phases?["captureOCRQueue"]?["count"] as? Int, 1)
        gate.signal()
        // The middle frame left the queue before it could start recognition.
        // The first completion cannot replace the already queued newest job.
        let latest = try await read(reader, x: 2)
        XCTAssertEqual((latest["lines"] as? [[String: Any]])?.first?["text"] as? String, "2")
        _ = try await read(reader, x: 2)
        XCTAssertEqual(stub.calls, 2)
    }

    @MainActor func testCancelledRecognitionDoesNotBecomeEvidence() async throws {
        let gate = DispatchSemaphore(value: 0)
        let stub = Recognizer(gate: gate)
        let reader = CaptureOCR.Reader(recognize: stub.recognize)
        let task = Task { @MainActor in _ = try await read(reader) }
        let deadline = ContinuousClock.now + .seconds(1)
        while stub.calls == 0, ContinuousClock.now < deadline { try await Task.sleep(for: .milliseconds(1)) }
        XCTAssertEqual(stub.calls, 1)
        task.cancel()
        do {
            try await task.value
            XCTFail("Cancellation should be reported")
        } catch is CancellationError {}
        gate.signal()
        let result = try await read(reader)
        XCTAssertEqual((result["lines"] as? [[String: Any]])?.first?["text"] as? String, "2")
        XCTAssertEqual(stub.calls, 2)
    }

    @MainActor func testExpiredCollectionBudgetKeepsPixelsAndSkipsVision() async throws {
        let stub = Recognizer()
        let reader = CaptureOCR.Reader(recognize: stub.recognize)
        let budget = ObservationBudget(deadline: 2, startedAt: 0, clock: { 1.9 })
        let value = try await RequestDiagnostics.$observationBudget.withValue(budget) { try await read(reader) }
        XCTAssertEqual(value["status"] as? String, "unavailable")
        XCTAssertEqual(stub.calls, 0)
        let fresh = try await read(reader)
        XCTAssertEqual(fresh["status"] as? String, "complete")
        XCTAssertEqual(stub.calls, 1)
    }

    @MainActor func testShortCollectionBudgetStopsBeforeRequestDeadline() async throws {
        let gate = DispatchSemaphore(value: 0)
        defer { gate.signal() }
        let stub = Recognizer(gate: gate)
        let reader = CaptureOCR.Reader(recognize: stub.recognize)
        let now = ProcessInfo.processInfo.systemUptime
        let budget = ObservationBudget(collectionDeadline: now + 0.05)
        let response = try await RequestDiagnostics.$deadline.withValue(now + 0.5) {
            try await RequestDiagnostics.$observationBudget.withValue(budget) { try await read(reader) }
        }
        XCTAssertEqual(response["status"] as? String, "unavailable")
        XCTAssertTrue((response["reason"] as? String)?.contains("pixels") == true)
    }

    @MainActor func testActiveReuseExpiresAfterIdleTimeAndCannotDelayReplacement() async throws {
        let stub = Recognizer()
        let reader = CaptureOCR.Reader(lifetime: 0.2, recognize: stub.recognize)
        _ = try await read(reader)
        try await Task.sleep(for: .milliseconds(120))
        _ = try await read(reader)
        try await Task.sleep(for: .milliseconds(120))
        _ = try await read(reader)
        XCTAssertEqual(stub.calls, 1)
        _ = try await read(reader, bytes: "Aw==")
        XCTAssertEqual(stub.calls, 2)
        try await Task.sleep(for: .milliseconds(250))
        _ = try await read(reader, bytes: "Aw==")
        XCTAssertEqual(stub.calls, 3)
    }

    @MainActor func testExpiredEvidenceIsNotReusedAndTimersDoNotRetainReader() async throws {
        let stub = Recognizer()
        var owner: CaptureOCR.Reader? = CaptureOCR.Reader(lifetime: 0.02, recognize: stub.recognize)
        let alive = { [weak owner] in owner != nil }
        _ = try await read(XCTUnwrap(owner))
        try await Task.sleep(for: .milliseconds(60))
        _ = try await read(XCTUnwrap(owner))
        XCTAssertEqual(stub.calls, 2)
        owner = nil
        XCTAssertFalse(alive())
    }

    func testExactWindowFrameIsOptionalAndCannotRedirectARead() throws {
        var fields: [String: Any] = [
            "operation": "read",
            "target": [
                "session": "s", "instance": "app", "rootWindow": "root", "surface": "window",
                "node": NSNull(), "capture": NSNull()
            ] as [String: Any],
            "kind": "window", "maxDimension": 2048, "windowFrame": "cua0123456789abcdef"
        ]
        XCTAssertNoThrow(try NativeCaptureRequest(fields))
        fields["visualText"] = true
        XCTAssertThrowsError(try NativeCaptureRequest(fields))
        fields["visualText"] = false
        fields["windowFrame"] = "/foreign"
        XCTAssertThrowsError(try NativeCaptureRequest(fields))
    }

    func testLegacyAndNegotiatedCaptureRequestFields() throws {
        var fields: [String: Any] = [
            "operation": "read",
            "target": [
                "session": "worker", "instance": "app", "rootWindow": "root", "surface": "window",
                "node": NSNull(), "capture": NSNull()
            ] as [String: Any],
            "kind": "window", "maxDimension": 2048, "visualText": true
        ]
        XCTAssertFalse(try NativeCaptureRequest(fields).visualTextConfidence)
        fields["visualTextConfidence"] = true
        XCTAssertTrue(try NativeCaptureRequest(fields).visualTextConfidence)
        fields["visualTextConfidence"] = "yes"
        XCTAssertThrowsError(try NativeCaptureRequest(fields))
    }
}
