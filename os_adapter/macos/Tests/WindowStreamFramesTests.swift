// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreMedia
import CoreVideo
import os
@preconcurrency import ScreenCaptureKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class WindowStreamFramesTests: XCTestCase {
    private let mapping = WindowGeometry.WindowMapping(id: 827, pid: 24,
        frame: CGRect(x: 30, y: 40, width: 96, height: 64), title: nil, width: 48, height: 32)
    private let rect = CGRect(x: 0, y: 0, width: 24, height: 16)

    private func geometry(
        _ rect: CGRect? = nil, contentScale: CGFloat = 0.25, scaleFactor: CGFloat = 2
    ) throws -> WindowStreamFrames.Geometry {
        try XCTUnwrap(WindowStreamFrames.Geometry(attachments: [
            .contentRect: (rect ?? self.rect).dictionaryRepresentation,
            .contentScale: contentScale, .scaleFactor: scaleFactor,
        ]))
    }

    private func makePixels(width: Int = 48, height: Int = 32, fill: UInt8? = nil) throws -> CVPixelBuffer {
        var buffer: CVPixelBuffer?
        let status = CVPixelBufferCreate(kCFAllocatorDefault, width, height, kCVPixelFormatType_32BGRA, nil, &buffer)
        XCTAssertEqual(status, kCVReturnSuccess)
        let pixels = try XCTUnwrap(buffer)
        if let fill {
            XCTAssertEqual(CVPixelBufferLockBaseAddress(pixels, []), kCVReturnSuccess)
            defer { CVPixelBufferUnlockBaseAddress(pixels, []) }
            let bytes = try XCTUnwrap(CVPixelBufferGetBaseAddress(pixels))
            memset(bytes, Int32(fill), CVPixelBufferGetBytesPerRow(pixels) * height)
        }
        return pixels
    }

    private func makeSampleBuffer(info: [SCStreamFrameInfo: Any]) throws -> CMSampleBuffer {
        let pixels = try makePixels()
        var format: CMVideoFormatDescription?
        XCTAssertEqual(CMVideoFormatDescriptionCreateForImageBuffer(
            allocator: kCFAllocatorDefault, imageBuffer: pixels, formatDescriptionOut: &format), noErr)
        var buffer: CMSampleBuffer?
        var timing = CMSampleTimingInfo(
            duration: .invalid, presentationTimeStamp: CMTime(value: 1, timescale: 1), decodeTimeStamp: .invalid)
        XCTAssertEqual(CMSampleBufferCreateReadyWithImageBuffer(
            allocator: kCFAllocatorDefault, imageBuffer: pixels, formatDescription: try XCTUnwrap(format),
            sampleTiming: &timing, sampleBufferOut: &buffer), noErr)
        let sample = try XCTUnwrap(buffer)
        let attachments = try XCTUnwrap(CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: true))
        let first = try XCTUnwrap(CFArrayGetValueAtIndex(attachments, 0))
        let dictionary = unsafeBitCast(first, to: CFMutableDictionary.self)
        for (key, value) in info {
            let k = key.rawValue as NSString
            let v = value as AnyObject
            CFDictionarySetValue(dictionary, Unmanaged.passUnretained(k).toOpaque(), Unmanaged.passUnretained(v).toOpaque())
        }
        return sample
    }

    func testDesktopCanConfirmFramesWithoutAWindowOwner() async throws {
        let key = FrameStreamTarget.Key(process: nil, id: 1, kind: "desktop", width: 48, height: 32, crop: nil)
        let target = FrameStreamTarget(key: key, filter: SCContentFilter(), frame: mapping.frame)
        let name = "cua" + UUID().uuidString.prefix(18)
        let sample = try makeSampleBuffer(info: [
            .status: SCFrameStatus.complete.rawValue, .displayTime: UInt64(100),
            .contentRect: rect.dictionaryRepresentation, .contentScale: 0.25, .scaleFactor: 2.0,
        ])
        let producer = try FrameStreamProducer(target: target, name: String(name), fps: 30)
        let source = SCStream(filter: target.filter, configuration: SCStreamConfiguration(), delegate: nil)
        producer.stream(source, didOutputSampleBuffer: sample, of: .screen)
        do {
            let confirmed = try await producer.confirm(after: FrameStreamProducer.nanoseconds(100))
            XCTAssertTrue(confirmed)
        } catch {
            await producer.stop()
            throw error
        }
        await producer.stop()
    }

    func testSynchronizedProducerSharesEncodedFramesAndRetiresInvalidGeometry() async throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let key = FrameStreamTarget.Key(process: process, id: mapping.id, kind: "window", width: 48, height: 32, crop: nil)
        let target = FrameStreamTarget(key: key, filter: SCContentFilter(), frame: mapping.frame)
        let name = "cua" + UUID().uuidString.prefix(18)
        let producer = try FrameStreamProducer(target: target, name: String(name), fps: 8)
        let source = SCStream(filter: target.filter, configuration: SCStreamConfiguration(), delegate: nil)
        do {
            var info: [SCStreamFrameInfo: Any] = [
                .status: SCFrameStatus.complete.rawValue, .displayTime: UInt64(10),
                .contentRect: rect.dictionaryRepresentation, .contentScale: 0.25, .scaleFactor: 2.0,
            ]
            producer.stream(source, didOutputSampleBuffer: try makeSampleBuffer(info: info), of: .screen)
            var params: [String: Any] = [
                "sequence": UInt64(1), "format": "png", "maxWidth": 48, "maxHeight": 32, "maxBytes": 8192
            ]
            XCTAssertEqual(try producer.render(params)["cached"] as? Bool, false)
            let eligible = try await producer.confirm(after: FrameStreamProducer.nanoseconds(10))
            XCTAssertTrue(eligible)
            let request = WindowGeometry.WindowMapping(id: mapping.id, pid: process.pid, frame: mapping.frame,
                                                       title: "title changed", width: 24, height: 16)
            let screenshot = try await producer.windowPixels(request, after: 10)
            XCTAssertEqual(screenshot?.image.width, 24)
            XCTAssertEqual(screenshot?.image.height, 16)
            let stale = try await producer.windowPixels(request, after: 11)
            XCTAssertNil(stale)
            let first = UUID(), second = UUID()
            var deliveries = [Int]()
            let a = WindowPreviewDelivery(encode: { _ in Data([1]) }, send: { _ in deliveries.append(1) })
            let b = WindowPreviewDelivery(encode: { _ in Data([2]) }, send: { _ in deliveries.append(2) })
            producer.attach(a, id: first, retired: { _ in })
            producer.attach(b, id: second, retired: { _ in })
            a.sent()
            b.sent()
            producer.detach(first)
            XCTAssertEqual(deliveries, [1, 2])
            let idle: [SCStreamFrameInfo: Any] = [.status: SCFrameStatus.idle.rawValue, .displayTime: UInt64(12)]
            producer.stream(source, didOutputSampleBuffer: try makeSampleBuffer(info: idle), of: .screen)
            XCTAssertEqual(try producer.render(params)["cached"] as? Bool, true)
            let fresh = try await producer.windowPixels(request, after: 11)
            XCTAssertEqual(fresh?.sequence, screenshot?.sequence)
            let firstSource = try XCTUnwrap(screenshot?.pixelSource(request))
            let latestSource = try XCTUnwrap(fresh?.pixelSource(request))
            XCTAssertEqual(firstSource["kind"] as? String, "stream")
            let frameID = try XCTUnwrap(firstSource["frameId"] as? String)
            XCTAssertFalse(frameID.contains(name))
            XCTAssertEqual(latestSource["frameId"] as? String, frameID)
            let captured = String(FrameStreamProducer.nanoseconds(10))
            XCTAssertEqual(firstSource["confirmedMonotonicNs"] as? String, captured)
            XCTAssertEqual(latestSource["capturedMonotonicNs"] as? String, captured)
            XCTAssertEqual(latestSource["confirmedMonotonicNs"] as? String, String(FrameStreamProducer.nanoseconds(12)))
            XCTAssertEqual(deliveries, [1, 2])
            params["sequence"] = UInt64(2)
            XCTAssertTrue(try producer.render(params).isEmpty)
            info[.contentScale] = 0.5
            info[.displayTime] = UInt64(15)
            producer.stream(source, didOutputSampleBuffer: try makeSampleBuffer(info: info), of: .screen)
            XCTAssertFalse(producer.available)
            XCTAssertEqual(deliveries, [1, 2, 2])
            params["sequence"] = UInt64(1)
            XCTAssertTrue(try producer.render(params).isEmpty)
        } catch {
            await producer.stop()
            throw error
        }
        await producer.stop()
    }

    private func verifyMissingFrame(_ frames: WindowStreamFrames, after time: UInt64) async throws {
        do {
            _ = try await frames.image(after: time, mapping: mapping, check: {}, waitLimit: .zero)
            XCTFail("no frame with exact fresh geometry should be delivered")
        } catch is WindowCapturePending {}
    }

    func testExactRetinaFrameUsesOriginalPointToPixelGeometry() throws {
        let exact = try geometry()
        XCTAssertTrue(exact.matches(mapping, width: 48, height: 32))
        XCTAssertFalse(exact.matches(mapping, width: 47, height: 32))
        XCTAssertFalse(try geometry(rect.offsetBy(dx: 1, dy: 0)).matches(mapping, width: 48, height: 32))
        XCTAssertFalse(try geometry(rect.insetBy(dx: 1, dy: 1)).matches(mapping, width: 48, height: 32))
        XCTAssertFalse(try geometry(contentScale: 0.5).matches(mapping, width: 48, height: 32))
        XCTAssertNil(WindowStreamFrames.Geometry(attachments: [
            .contentRect: rect.dictionaryRepresentation, .contentScale: CGFloat.infinity, .scaleFactor: 2.0,
        ]))
    }

    func testWindowFrameIdleConfirmationPreservesOriginalPixelSource() async throws {
        let frames = WindowStreamFrames(), exact = try geometry(), pixels = try makePixels()
        frames.record(status: .complete, displayedAt: 100, geometry: .observed(exact), pixels: pixels)
        let first = try await frames.windowPixels(after: 100, mapping: mapping, check: {}).pixelSource(mapping)
        frames.record(status: .idle, displayedAt: 150, geometry: .observed(exact))
        let next = try await frames.windowPixels(after: 150, mapping: mapping, check: {}).pixelSource(mapping)
        XCTAssertEqual(first["kind"] as? String, "stream")
        XCTAssertNotNil(first["frameId"] as? String)
        XCTAssertEqual(first["frameId"] as? String, next["frameId"] as? String)
        XCTAssertEqual(first["capturedNs"] as? String, next["capturedNs"] as? String)
        XCTAssertEqual(next["capturedMonotonicNs"] as? String, String(FrameStreamProducer.nanoseconds(100)))
        XCTAssertEqual(next["confirmedMonotonicNs"] as? String, String(FrameStreamProducer.nanoseconds(150)))
        frames.record(status: .complete, displayedAt: 200, geometry: .observed(exact), pixels: pixels)
        let newer = try await frames.windowPixels(after: 200, mapping: mapping, check: {}).pixelSource(mapping)
        XCTAssertNotEqual(first["frameId"] as? String, newer["frameId"] as? String)
    }

    func testFreshFrameOrGeometryCertifiedIdleUsesTheExactPixelBuffer() async throws {
        let frames = WindowStreamFrames(), exact = try geometry(), pixels = try makePixels()
        frames.record(status: .started, displayedAt: 10, geometry: .observed(exact), pixels: pixels)
        let initial = try await frames.image(after: 10, mapping: mapping, check: {})
        XCTAssertEqual(initial.width, mapping.width)
        XCTAssertEqual(initial.height, mapping.height)
        try await verifyMissingFrame(frames, after: 11)

        frames.record(status: .idle, displayedAt: 12, geometry: .observed(exact))
        let unchanged = try await frames.image(after: 12, mapping: mapping, check: {})
        XCTAssertEqual(unchanged.width, mapping.width)
        XCTAssertEqual(unchanged.height, mapping.height)

        frames.record(status: .blank, displayedAt: 13, geometry: .observed(exact))
        frames.record(status: .idle, displayedAt: 14, geometry: .observed(exact))
        frames.record(status: .complete, displayedAt: 13, geometry: .observed(exact), pixels: pixels)
        try await verifyMissingFrame(frames, after: 13)
        frames.record(status: .complete, displayedAt: 15, geometry: .observed(exact), pixels: pixels)
        _ = try await frames.image(after: 15, mapping: mapping, check: {})
    }

    func testCoreMediaAttachmentsGateFreshStreamPixels() async throws {
        let frames = WindowStreamFrames()
        let exact = try geometry()
        let sample = try makeSampleBuffer(info: [
            .status: SCFrameStatus.complete.rawValue, .displayTime: UInt64(10),
            .contentRect: rect.dictionaryRepresentation, .contentScale: 0.25, .scaleFactor: 2.0,
        ])
        frames.record(sample)
        let returned = try await frames.image(after: 10, mapping: mapping, check: {})
        XCTAssertEqual(returned.width, mapping.width)
        XCTAssertEqual(returned.height, mapping.height)

        frames.record(try makeSampleBuffer(info: [:]))
        frames.record(status: .idle, displayedAt: 11, geometry: .observed(exact))
        try await verifyMissingFrame(frames, after: 11)
    }

    func testTimestampedIdleWithoutGeometryCanExtendTheLastCompleteFrame() async throws {
        let frames = WindowStreamFrames()
        frames.record(status: .complete, displayedAt: 10, geometry: .observed(try geometry()), pixels: try makePixels())
        frames.record(try makeSampleBuffer(info: [
            .status: SCFrameStatus.idle.rawValue, .displayTime: UInt64(9),
        ]))
        try await verifyMissingFrame(frames, after: 11)

        frames.record(try makeSampleBuffer(info: [
            .status: SCFrameStatus.idle.rawValue, .displayTime: UInt64(11),
        ]))
        let image = try await frames.image(after: 11, mapping: mapping, check: {}, waitLimit: .zero)
        XCTAssertEqual(image.width, mapping.width)
        XCTAssertEqual(image.height, mapping.height)
    }

    func testOmittedIdleCannotRevivePixelsAcrossBadGeometryOrAConfigurationChange() async throws {
        let frames = WindowStreamFrames(), exact = try geometry(), pixels = try makePixels()
        frames.record(status: .complete, displayedAt: 10, geometry: .observed(exact), pixels: pixels)
        frames.record(try makeSampleBuffer(info: [
            .status: SCFrameStatus.idle.rawValue, .displayTime: UInt64(11), .contentScale: CGFloat.infinity,
        ]))
        frames.record(status: .idle, displayedAt: 12, geometry: .omitted)
        try await verifyMissingFrame(frames, after: 12)

        frames.record(status: .complete, displayedAt: 13, geometry: .observed(exact), pixels: pixels)
        frames.configurationWillChange(at: 15)
        frames.record(status: .idle, displayedAt: 16, geometry: .omitted)
        try await verifyMissingFrame(frames, after: 16)

        frames.record(status: .complete, displayedAt: 18, geometry: .observed(exact), pixels: pixels)
        frames.record(status: .idle, displayedAt: 19, geometry: .omitted)
        let image = try await frames.image(after: 19, mapping: mapping, check: {}, waitLimit: .zero)
        XCTAssertEqual(image.width, mapping.width)
        XCTAssertEqual(image.height, mapping.height)

        let delayed = WindowStreamFrames()
        delayed.configurationWillChange(at: 20)
        delayed.record(status: .complete, displayedAt: 19, geometry: .observed(exact), pixels: pixels)
        delayed.record(status: .idle, displayedAt: 21, geometry: .omitted)
        try await verifyMissingFrame(delayed, after: 21)
    }

    func testFrameGeometryConflictAndRetirementCannotReuseOlderPixels() async throws {
        let frames = WindowStreamFrames(), exact = try geometry(), pixels = try makePixels()
        frames.record(status: .complete, displayedAt: 10, geometry: .observed(exact), pixels: pixels)
        frames.record(status: .idle, displayedAt: 11, geometry: .observed(try geometry(rect.offsetBy(dx: 1, dy: 0))))
        frames.record(status: .idle, displayedAt: 12, geometry: .observed(exact))
        try await verifyMissingFrame(frames, after: 11)

        frames.record(status: .complete, displayedAt: 13, geometry: .observed(exact), pixels: try makePixels(width: 47))
        try await verifyMissingFrame(frames, after: 13)
        frames.record(status: .complete, displayedAt: 14, geometry: .observed(exact), pixels: pixels)
        var checks = 0
        do {
            _ = try await frames.image(after: 14, mapping: mapping, check: {
                checks += 1
                if checks == 3 { frames.stop() }
            })
            XCTFail("the retired collector cannot hand an already converted frame to a caller")
        } catch is WindowCapturePending {}
        XCTAssertEqual(checks, 3)
        frames.record(status: .complete, displayedAt: 15, geometry: .observed(exact), pixels: pixels)
        try await verifyMissingFrame(frames, after: 15)
    }

    func testTerminalCallbackPreventsDeliveryBeforeQueuedLifecycleRuns() async throws {
        let exact = try geometry(), pixels = try makePixels()
        for code in [SCStreamError.Code.userStopped, .failedApplicationConnectionInterrupted] {
            let frames = WindowStreamFrames(), replacement = WindowStreamFrames()
            frames.record(status: .complete, displayedAt: 10, geometry: .observed(exact), pixels: pixels)
            replacement.record(status: .complete, displayedAt: 11, geometry: .observed(exact), pixels: pixels)
            let error = NSError(domain: SCStreamErrorDomain, code: code.rawValue)
            let (canFinish, finish) = AsyncStream<Void>.makeStream()
            var lifecycle: Task<Void, Never>?
            var processed = false
            var checks = 0
            do {
                _ = try await frames.image(after: 10, mapping: mapping, check: {
                    checks += 1
                    if checks == 3 {
                        frames.terminate(error) {
                            lifecycle = Task { @MainActor in
                                for await _ in canFinish { break }
                                processed = true
                            }
                        }
                    }
                }, waitLimit: .zero)
                XCTFail("a native terminal callback must prevent delivery before the lifecycle task executes")
            } catch let actual as NSError {
                XCTAssertEqual(actual, error)
                XCTAssertEqual(WindowCaptureRefused.systemResponse(actual) != nil, code == .userStopped)
                XCTAssertEqual(WindowCaptureRetry.permits(actual, originalWindowKnown: true), code != .userStopped)
            }
            XCTAssertEqual(checks, 3)
            XCTAssertFalse(processed)
            finish.finish()
            await lifecycle?.value
            XCTAssertTrue(processed)

            let image = try await replacement.image(after: 11, mapping: mapping, check: {}, waitLimit: .zero)
            XCTAssertEqual(image.width, mapping.width)
        }
    }

    func testWaitHonorsCancellationAndTheOuterBudget() async throws {
        let frames = WindowStreamFrames()
        let cancelled = Task { @MainActor in
            try await frames.image(after: 10, mapping: mapping, check: {})
        }
        cancelled.cancel()
        do {
            _ = try await cancelled.value
            XCTFail("must preserve cancellation when no frame is yet available")
        } catch is CancellationError {}

        do {
            _ = try await RequestDiagnostics.$deadline.withValue(ProcessInfo.processInfo.systemUptime - 1) {
                try await frames.image(after: 10, mapping: mapping, check: {})
            }
            XCTFail("must preserve the outer request deadline")
        } catch is RequestDeadlineExceeded {}
    }

    func testFrameReceivedDuringCollectionCanBeFinalizedInTheReserve() async throws {
        let frames = WindowStreamFrames(), pixels = try makePixels(), exact = try geometry()
        let started = ProcessInfo.processInfo.systemUptime
        let budget = ObservationBudget(deadline: started + 1_000, startedAt: started, clock: { started + 999.75 })
        frames.record(status: .complete, displayedAt: 10, geometry: .observed(exact), pixels: pixels)

        let image = try await RequestDiagnostics.$observationBudget.withValue(budget) {
            try await frames.image(after: 10, mapping: mapping, check: {}, waitLimit: .zero)
        }
        XCTAssertFalse(budget.canCollect())
        XCTAssertEqual(image.width, mapping.width)
        XCTAssertEqual(image.height, mapping.height)
    }

    func testFrameDecodeCompletesWhenItCrossesTheCollectionCutoff() async throws {
        let frames = WindowStreamFrames(), pixels = try makePixels(), exact = try geometry()
        let started = ProcessInfo.processInfo.systemUptime
        let clock = OSAllocatedUnfairLock(initialState: started)
        let budget = ObservationBudget(deadline: started + 1_000, startedAt: started, clock: { clock.withLock { $0 } })
        frames.record(status: .complete, displayedAt: 10, geometry: .observed(exact), pixels: pixels)
        var checks = 0
        let image = try await RequestDiagnostics.$observationBudget.withValue(budget) {
            try await frames.image(after: 10, mapping: mapping, check: {
                checks += 1
                if checks == 3 { clock.withLock { $0 = started + 999.75 } }
            }, waitLimit: .zero)
        }
        XCTAssertFalse(budget.canCollect())
        XCTAssertEqual(image.width, mapping.width)
    }

    func testSuspendedPreparationRetainsOnTimePixelsButRejectsLateOrInvalidatedFrames() async throws {
        enum Result: CaseIterable { case onTime, lateOnly, invalidated, cancelled }
        let original = try makePixels(fill: 0x33), subsequent = try makePixels(fill: 0x77)
        let exact = try geometry(), conflict = try geometry(rect.offsetBy(dx: 1, dy: 0))
        for result in Result.allCases {
            let clock = OSAllocatedUnfairLock(initialState: 0.0)
            let uptime: @Sendable () -> TimeInterval = { clock.withLock { $0 } }
            let budget = ObservationBudget(deadline: 10, startedAt: 0, clock: uptime)
            let frames = WindowStreamFrames(uptime: uptime)
            let (preparing, preparation) = AsyncStream<Void>.makeStream()
            let (finished, finish) = AsyncStream<Void>.makeStream()
            let capture = Task { @MainActor in
                try await RequestDiagnostics.$observationBudget.withValue(budget) {
                    try await frames.image(after: 10, mapping: mapping, check: {}, waitLimit: .zero) { requestedAt in
                        frames.configurationWillChange(at: requestedAt)
                        preparation.yield(())
                        preparation.finish()
                        for await _ in finished { break }
                    }
                }
            }
            for await _ in preparing { break }
            clock.withLock { $0 = 9.25 }
            if result != .lateOnly {
                frames.record(status: .complete, displayedAt: 11, geometry: .observed(exact), pixels: original)
            }
            clock.withLock { $0 = result == .lateOnly ? budget.collectionDeadline : 9.75 }
            frames.record(status: .complete, displayedAt: 12,
                          geometry: .observed(result == .invalidated ? conflict : exact), pixels: subsequent)
            if result == .cancelled { capture.cancel() }
            finish.finish()
            do {
                let image = try await capture.value
                XCTAssertEqual(result, .onTime)
                let bytes = try XCTUnwrap(image.dataProvider?.data) as Data
                XCTAssertEqual(bytes.first, 0x33)
            } catch {
                switch result {
                case .onTime: throw error
                case .cancelled: XCTAssertTrue(error is CancellationError)
                case .lateOnly, .invalidated: XCTAssertTrue(error is ObservationBudgetExceeded)
                }
            }
        }
    }
}
