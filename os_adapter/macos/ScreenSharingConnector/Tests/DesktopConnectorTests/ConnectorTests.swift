// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import XCTest
@testable import DesktopConnector

final class ConnectorTests: XCTestCase {
    func testOnlyOneOwnerAndStaleStopCannotEndReplacement() throws {
        var state = SingleConnection()
        let first = try XCTUnwrap(state.begin("B"))
        XCTAssertNil(try state.begin("B"))
        XCTAssertThrowsError(try state.begin("C"))
        state.ready(first)
        XCTAssertNil(try state.begin("B"))
        state.fail(first, "closed")
        XCTAssertThrowsError(try state.begin("B"))
        state = SingleConnection()
        let next = try XCTUnwrap(state.begin("B"))
        XCTAssertNotEqual(next, first)
        XCTAssertThrowsError(try state.stop(first))
        state.ready(first)
        state.fail(first, "late error")
        XCTAssertEqual(state.status.state, .connecting)
        state.ready(next)
        try state.stop(next)
        state.ready(next)
        XCTAssertThrowsError(try state.begin("B"))
        XCTAssertEqual(state.status.state, .stopping)
    }

    func testVirtualOfferAndFinalServerDecision() throws {
        let offer = Data([0, 1, 0, 0, 0, 4, 0, 0, 0, 0]) + Data("console".utf8)
        let request = try VirtualLogin.selection(for: offer)
        XCTAssertEqual(request.count, 74)
        XCTAssertEqual(request[8], 2)
        XCTAssertEqual(request[10..<17], Data("console".utf8))
        XCTAssertThrowsError(try VirtualLogin.selection(for: Data(repeating: 0, count: 10)))
        XCTAssertFalse(try VirtualLogin.granted(Data([0, 1, 0, 0, 0, 2])))
        XCTAssertTrue(try VirtualLogin.granted(Data([0, 1, 0, 0, 0, 4])))
        XCTAssertThrowsError(try VirtualLogin.granted(Data([0, 1, 0, 0, 0, 1])))
    }

    func testRetinaSamplingAcrossUnalignedRectangleBoundaries() {
        var canvas = PreviewCanvas(DisplaySize(width: 9232, height: 2880))
        XCTAssertLessThanOrEqual(canvas.width, 1440)
        XCTAssertLessThanOrEqual(canvas.height, 900)
        XCTAssertLessThan(canvas.pixels.count, 6 * 1024 * 1024)
        let step = canvas.step
        let bytes = Data((0..<(step * 2)).flatMap { [UInt8($0), 20, 30, 0] })
        canvas.copy(bytes, x: 1, y: step, columns: step * 2, rows: 1)
        let index = (canvas.width + 1) * 4
        XCTAssertEqual(canvas.pixels[index..<index + 4], Data([UInt8(step - 1), 20, 30, 255]))
        XCTAssertEqual(canvas.pixels[index - 4..<index], Data(repeating: 0, count: 4))
    }

    func testPublishedPreviewRetainsItsOwnPixelSnapshot() throws {
        var canvas = PreviewCanvas(DisplaySize(width: 2, height: 1))
        let initial = Data([5, 19, 218, 0, 75, 47, 9, 0])
        canvas.copy(initial, x: 0, y: 0, columns: 2, rows: 1)
        let frame = try XCTUnwrap(canvas.image())
        canvas.copy(Data(repeating: 0, count: 4), x: 0, y: 0, columns: 1, rows: 1)
        let updated = try XCTUnwrap(canvas.image())

        XCTAssertEqual(frame.width, 2)
        XCTAssertEqual(frame.height, 1)
        XCTAssertEqual(frame.bitsPerPixel, 32)
        XCTAssertEqual(frame.bytesPerRow, 8)
        XCTAssertEqual(frame.alphaInfo, .premultipliedFirst)
        XCTAssertTrue(frame.bitmapInfo.contains(.byteOrder32Little))
        XCTAssertEqual(try XCTUnwrap(frame.dataProvider?.data) as Data, Data([5, 19, 218, 255, 75, 47, 9, 255]))
        XCTAssertEqual(try XCTUnwrap(updated.dataProvider?.data) as Data, Data([0, 0, 0, 255, 75, 47, 9, 255]))
    }

    func testRepeatedGeometryDoesNotRequestAnotherFullFrame() throws {
        var region = PreviewRegion()
        let screen = DisplaySize(width: 9232, height: 2880)
        let first = try XCTUnwrap(region.start(screen))
        XCTAssertNil(region.start(screen))
        XCTAssertEqual(region.start(screen, framebufferReset: true), first)
        XCTAssertNotNil(region.start(DisplaySize(width: 1440, height: 900)))
        XCTAssertEqual(region.stop()?.prefix(4), Data([9, 0, 0, 0]))
        XCTAssertNil(region.stop())
        XCTAssertEqual(region.start(screen), first)
    }
}
