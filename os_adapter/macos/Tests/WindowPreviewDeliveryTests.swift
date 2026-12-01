// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreVideo
import Network
import ScreenCaptureKit
import XCTest
@testable import ComputerUseDriver

final class WindowPreviewDeliveryTests: XCTestCase {
    @MainActor func testDebugPreviewUsesDisplayPixelsWithinTheRequestedFrameBudget() {
        let window = CGSize(width: 1200, height: 900)
        let debug = WindowPreviewStream(maxDimension: "1600")
        XCTAssertEqual(debug.captureSize(window, pointPixelScale: 2).width, 1600)
        XCTAssertEqual(debug.captureSize(window, pointPixelScale: 2).height, 1200)
        XCTAssertEqual(debug.captureSize(window, pointPixelScale: 1).width, 1200)
        XCTAssertEqual(WindowPreviewStream(maxDimension: nil).captureSize(window, pointPixelScale: 2).width, 800)
    }

    private func image() throws -> CVPixelBuffer {
        var buffer: CVPixelBuffer?
        let result = CVPixelBufferCreate(nil, 4, 4, kCVPixelFormatType_32BGRA, nil, &buffer)
        XCTAssertEqual(result, kCVReturnSuccess)
        return try XCTUnwrap(buffer)
    }

    func testLastInvalidationClearsEvenWhilePreviousImageIsSending() throws {
        for status in [SCFrameStatus.blank, .suspended, .stopped] {
            var packets = [Data]()
            let delivery = WindowPreviewDelivery(encode: { _ in Data([1]) }, send: { packets.append($0) })
            delivery.offer(.complete, pixels: try image())
            delivery.offer(status, pixels: nil)
            XCTAssertEqual(packets, [Data([1])])
            delivery.sent()
            XCTAssertEqual(packets, [Data([1]), Data()])
        }
    }

    func testBackpressureRetainsOnlyTheNewestUndeliveredImageAndSkipsIdleSamples() throws {
        let first = try image(), intermediate = try image(), last = try image()
        var encoded = [CVPixelBuffer](), packets = [Data]()
        let delivery = WindowPreviewDelivery(encode: { encoded.append($0); return Data([UInt8(encoded.count)]) },
                                             send: { packets.append($0) })
        delivery.offer(.complete, pixels: first)
        delivery.offer(.complete, pixels: intermediate)
        delivery.offer(.complete, pixels: last)
        delivery.offer(.idle, pixels: nil)
        delivery.sent()
        XCTAssertEqual(packets.count, 2)
        XCTAssertTrue(encoded.last === last)
    }

    func testSingleChangeAfterCompletedSendDoesNotRequireAnotherScreenChange() throws {
        var packets = [Data]()
        let delivery = WindowPreviewDelivery(encode: { _ in Data([1]) }, send: { packets.append($0) })
        delivery.offer(.complete, pixels: try image())
        delivery.sent()
        delivery.offer(.blank, pixels: nil)
        XCTAssertEqual(packets, [Data([1]), Data()])
    }

    @MainActor func testOnlyCurrentPreviewUserStopSuspendsTheSession() async throws {
        let sharing = WindowSharing(), preview = WindowPreviewStream()
        let port = try XCTUnwrap(NWEndpoint.Port(rawValue: 9))
        let old = preview.openOutput(port: port, key: "a", name: "first", sharing: sharing)
        preview.stop()
        let current = preview.openOutput(port: port, key: "b", name: "second", sharing: sharing)
        defer { preview.stop() }
        let userStop = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue)
        await preview.sourceInterrupted(old, error: userStop, sharing: sharing)
        XCTAssertNoThrow(try sharing.checkAvailable())
        await preview.sourceInterrupted(current, error: userStop, sharing: sharing)
        XCTAssertThrowsError(try sharing.checkAvailable())
    }

    @MainActor func testUserStopIsRegisteredBeforeThePreviewConnectionIsReleased() async throws {
        let sharing = WindowSharing(), preview = WindowPreviewStream()
        let port = try XCTUnwrap(NWEndpoint.Port(rawValue: 9))
        let current = preview.openOutput(port: port, key: "k", name: "bound", sharing: sharing)
        var stops = 0
        sharing.onUserStop = {
            stops += 1
            XCTAssertTrue(preview.frames === current)
            let available: Void? = try? sharing.checkAvailable()
            XCTAssertNil(available)
            preview.stop()
        }
        let error = NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.userStopped.rawValue)
        await preview.sourceInterrupted(current, error: error, sharing: sharing)
        XCTAssertEqual(stops, 1)
        XCTAssertNil(preview.frames)
    }

    @MainActor func testNetworkDisconnectAndOtherCaptureErrorsOnlyStopWatching() async throws {
        for error: NSError? in [nil, NSError(domain: SCStreamErrorDomain,
                                              code: SCStreamError.Code.failedApplicationConnectionInterrupted.rawValue)] {
            let sharing = WindowSharing(), preview = WindowPreviewStream()
            let port = try XCTUnwrap(NWEndpoint.Port(rawValue: 9))
            let current = preview.openOutput(port: port, key: "k", name: "bound", sharing: sharing)
            await preview.sourceInterrupted(current, error: error, sharing: sharing)
            XCTAssertNil(preview.frames)
            XCTAssertNoThrow(try sharing.checkAvailable())
        }
    }

    @MainActor func testRemovingBorrowedPreviewPreservesTheSDKScreenOutputRegistration() throws {
        let sharing = WindowSharing(), preview = WindowPreviewStream(), collector = WindowStreamFrames()
        let stream = SCStream(filter: SCContentFilter(), configuration: SCStreamConfiguration(), delegate: collector)
        try stream.addStreamOutput(collector, type: .screen, sampleHandlerQueue: .global())
        let output = preview.openOutput(port: try XCTUnwrap(.init(rawValue: 9)), key: "k", name: "", sharing: sharing)
        preview.attachBorrowed(stream, collector: collector, output: output)
        preview.stop()
        XCTAssertNoThrow(try stream.removeStreamOutput(collector, type: .screen))
    }

    @MainActor func testBorrowedPreviewStartsFromCurrentPixelsAndFollowsInvalidationAndRecovery() async throws {
        let collector = WindowStreamFrames(), first = try image(), second = try image(), after = try image()
        let rect = CGRect(x: 0, y: 0, width: 4, height: 4)
        let geometry = try XCTUnwrap(WindowStreamFrames.Geometry(attachments: [
            .contentRect: rect.dictionaryRepresentation, .contentScale: CGFloat(1), .scaleFactor: CGFloat(1),
        ]))
        let mapping = WindowGeometry.WindowMapping(id: 123, pid: 2, frame: rect, title: nil, width: 4, height: 4)
        var packets = [Data]()
        let output = WindowPreviewDelivery(encode: { Data([$0 === first ? 1 : 2]) }, send: { packets.append($0) })
        collector.record(status: .complete, displayedAt: 1, geometry: .observed(geometry), pixels: first)
        collector.attachPreview(output)
        XCTAssertEqual(packets, [Data([1])])
        output.sent()
        collector.record(status: .idle, displayedAt: 2, geometry: .omitted)
        collector.record(status: .suspended, displayedAt: 3, geometry: .omitted)
        collector.record(status: .blank, displayedAt: 4, geometry: .omitted)
        output.sent()
        collector.record(status: .complete, displayedAt: 5, geometry: .observed(geometry), pixels: second)
        XCTAssertEqual(packets, [Data([1]), Data(), Data([2])])
        _ = try await collector.image(after: 5, mapping: mapping, check: {}, waitLimit: .zero)
        collector.detachPreview(output)
        output.sent()
        collector.record(status: .complete, displayedAt: 6, geometry: .observed(geometry), pixels: after)
        _ = try await collector.image(after: 6, mapping: mapping, check: {}, waitLimit: .zero)
        XCTAssertEqual(packets.count, 3)
    }

}
