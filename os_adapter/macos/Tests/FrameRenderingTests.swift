// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import ImageIO
import XCTest
@testable import ComputerUseDriver

final class FrameRenderingTests: XCTestCase {
    @MainActor func testOnlySameVersionAndSpecCanShareEncoding() async throws {
        let space = CGColorSpaceCreateDeviceRGB()
        let canvas = try XCTUnwrap(CGContext(data: nil, width: 180, height: 90, bitsPerComponent: 8,
                                              bytesPerRow: 0, space: space,
                                              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        let picture = try XCTUnwrap(canvas.makeImage())
        let cache = FrameRendering()
        var spec: [String: Any] = ["format": "jpeg", "maxWidth": 60, "maxHeight": 60, "maxBytes": 2048]
        let first = try cache.render(picture, sequence: 1, params: spec)
        XCTAssertEqual(first["width"] as? Int, 60)
        XCTAssertEqual(first["height"] as? Int, 30)
        let bytes = try XCTUnwrap(Data(base64Encoded: try XCTUnwrap(first["image"] as? String)))
        XCTAssertLessThanOrEqual(bytes.count, 2048)
        let source = try XCTUnwrap(CGImageSourceCreateWithData(bytes as CFData, nil))
        XCTAssertEqual(CGImageSourceCreateImageAtIndex(source, 0, nil)?.width, 60)
        XCTAssertEqual(try cache.render(picture, sequence: 1, params: spec)["cached"] as? Bool, true)
        XCTAssertEqual(try cache.render(picture, sequence: 2, params: spec)["cached"] as? Bool, false)
        spec["maxWidth"] = 40
        XCTAssertEqual(try cache.render(picture, sequence: 2, params: spec)["width"] as? Int, 40)
        spec["maxBytes"] = 1
        XCTAssertThrowsError(try cache.render(picture, sequence: 2, params: spec))
    }

    @MainActor func testWindowReadReusesOnlyTheMatchingVersionAndExactSize() async throws {
        let space = CGColorSpaceCreateDeviceRGB()
        let canvas = try XCTUnwrap(CGContext(data: nil, width: 120, height: 80, bitsPerComponent: 8,
                                              bytesPerRow: 0, space: space,
                                              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        let picture = try XCTUnwrap(canvas.makeImage())
        let cache = FrameRendering()
        let read = WindowPixels(picture, sequence: 2, rendering: cache)
        let first = try read.encodePNG()
        let prior = WindowPixels(picture, sequence: 1, rendering: cache)
        _ = try prior.encodePNG()
        let spec: [String: Any] = ["format": "png", "maxWidth": 120, "maxHeight": 80, "maxBytes": Int.max]
        let hit = try cache.render(picture, sequence: 2, params: spec)
        XCTAssertEqual(hit["cached"] as? Bool, true)
        XCTAssertEqual(hit["image"] as? String, first)
        let bytes = try XCTUnwrap(Data(base64Encoded: first))
        let source = try XCTUnwrap(CGImageSourceCreateWithData(bytes as CFData, nil))
        let decoded = try XCTUnwrap(CGImageSourceCreateImageAtIndex(source, 0, nil))
        XCTAssertEqual(decoded.width, 120)
        XCTAssertEqual(decoded.height, 80)
    }
}
