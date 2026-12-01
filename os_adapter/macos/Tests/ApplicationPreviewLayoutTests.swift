// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import XCTest
@testable import ComputerUseDriver

final class ApplicationPreviewLayoutTests: XCTestCase {
    func testOverlappingWindowsOnOneDisplayKeepTheSameViewportInEitherOrder() throws {
        let displays = [ApplicationPreviewLayout.Display(id: 1, frame: CGRect(x: 0, y: 0, width: 1000, height: 800), scale: 2)]
        let windows = [CGRect(x: 120, y: 80, width: 400, height: 300), CGRect(x: 360, y: 220, width: 200, height: 200)]
        let layout = try XCTUnwrap(ApplicationPreviewLayout(windows: windows, displays: displays, maxDimension: 800))
        XCTAssertEqual(layout, ApplicationPreviewLayout(windows: windows.reversed(), displays: displays, maxDimension: 800))
        XCTAssertEqual(layout.tiles.map(\.source), [CGRect(x: 120, y: 80, width: 440, height: 340)])
        XCTAssertEqual(layout.size, CGSize(width: 440, height: 340))
    }

    func testClipsToTheDisplaysAndPlacesTilesInTheSamePhysicalLayoutAtBoundedResolution() throws {
        let screens = [
            ApplicationPreviewLayout.Display(id: 1, frame: CGRect(x: -800, y: -100, width: 800, height: 600), scale: 1),
            ApplicationPreviewLayout.Display(id: 2, frame: CGRect(x: 0, y: 0, width: 800, height: 600), scale: 2),
        ]
        let windows = [CGRect(x: -1000, y: 100, width: 1600, height: 200)]
        let layout = try XCTUnwrap(ApplicationPreviewLayout(windows: windows, displays: screens, maxDimension: 700))
        XCTAssertEqual(layout.size, CGSize(width: 700, height: 100))
        XCTAssertEqual(layout.tiles.map(\.source), [.init(x: 0, y: 200, width: 800, height: 200),
                                                   .init(x: 0, y: 100, width: 600, height: 200)])
        XCTAssertEqual(layout.tiles.map(\.destination), [.init(x: 0, y: 0, width: 400, height: 100),
                                                        .init(x: 400, y: 0, width: 300, height: 100)])
        XCTAssertNil(ApplicationPreviewLayout(windows: [], displays: screens, maxDimension: 800))
    }
}
