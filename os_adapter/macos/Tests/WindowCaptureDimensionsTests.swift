// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import XCTest
@testable import ComputerUseDriver

@MainActor final class WindowCaptureDimensionsTests: XCTestCase {
    func testRecordedCanvasFrameHonorsThePixelCapAndKeepsItsCoordinateBasis() throws {
        let frame = CGRect(x: 0, y: 33, width: 1728, height: 1084)
        let dimensions = WindowCapture.pixelDimensions(frame.size, maxDimension: 900)
        XCTAssertEqual(dimensions.width, 900)
        XCTAssertEqual(dimensions.height, 565)

        let mapping = WindowGeometry.WindowMapping(
            id: 6819, pid: 32051, frame: frame, title: nil, width: dimensions.width, height: dimensions.height)
        let center = try NativeCapturedPointerPlan(mapping: mapping).point(CGPoint(x: 450, y: 282.5))
        XCTAssertEqual(center, CGPoint(x: 864, y: 575))

        let portrait = WindowCapture.pixelDimensions(CGSize(width: 1084, height: 1728), maxDimension: 900)
        XCTAssertEqual(portrait.width, 565)
        XCTAssertEqual(portrait.height, 900)
    }

    func testOrdinaryUnscaledWindowsAndSupportedCaptureBudgets() {
        let maps = WindowCapture.pixelDimensions(CGSize(width: 1024, height: 768), maxDimension: 2048)
        XCTAssertEqual(maps.width, 1024)
        XCTAssertEqual(maps.height, 768)
        let unbounded = WindowCapture.pixelDimensions(CGSize(width: 340.5, height: 209.25), maxDimension: nil)
        XCTAssertEqual(unbounded.width, 341)
        XCTAssertEqual(unbounded.height, 210)

        let sizes = [CGSize(width: 1728, height: 1084), CGSize(width: 1084, height: 1728),
                     CGSize(width: 1024, height: 768), CGSize(width: 1920, height: 1080),
                     CGSize(width: 2048.5, height: 1134.5)]
        for size in sizes {
            let invalidLimit = (1...4096).first { limit in
                let result = WindowCapture.pixelDimensions(size, maxDimension: limit)
                let expectedEdge = min(limit, Int(max(size.width, size.height).rounded(.up)))
                return result.width < 1 || result.height < 1 || max(result.width, result.height) != expectedEdge
            }
            XCTAssertNil(invalidLimit, "the longest dimension of \(size) must fit every supported limit")
        }
    }
}
