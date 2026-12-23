// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import XCTest
@testable import ComputerUseDriver

final class ApplicationPreviewLayoutTests: XCTestCase {
    private let owner = NativeProcessIdentity(pid: 12, parent: 1, seconds: 42, microseconds: 0, executable: "/app")

    func testTransientWindowsInsideTheViewportDoNotRestartCapture() {
        let display = ApplicationPreviewLayout.Display(id: 1, frame: CGRect(x: 0, y: 0, width: 2000, height: 1200),
                                                        scale: 2)
        let main = CGRect(x: 800, y: 215, width: 960, height: 672)
        func target(_ frames: [CGRect]) -> ApplicationPreviewTarget {
            let layout = ApplicationPreviewLayout(windows: frames, displays: [display], maxDimension: 800)
            let members = Dictionary(uniqueKeysWithValues: frames.indices.map { (CGWindowID($0 + 1), owner) })
            return ApplicationPreviewTarget(layout: layout, members: members)
        }
        let original = target([main])
        let popup = target([main, main.insetBy(dx: 100, dy: 100)])
        XCTAssertNotNil(original.layout)
        XCTAssertEqual(original.change(from: nil, interrupted: false), .replaceStreams)
        XCTAssertEqual(popup.change(from: original, interrupted: false), .updateFilter)
        XCTAssertEqual(popup.change(from: popup, interrupted: false), .none)
        XCTAssertEqual(original.change(from: popup, interrupted: false), .updateFilter)
        XCTAssertEqual(original.change(from: original, interrupted: true), .replaceStreams)
        let moved = target([main.offsetBy(dx: 5, dy: 0)])
        XCTAssertEqual(moved.change(from: original, interrupted: false), .replaceStreams)
        XCTAssertEqual(target([]).change(from: original, interrupted: false), .replaceStreams)
    }

    func testReusedWindowNumberDoesNotKeepTheOldProcessFilter() throws {
        let rect = CGRect(x: 0, y: 0, width: 800, height: 600)
        let screen = ApplicationPreviewLayout.Display(id: 1, frame: rect, scale: 1)
        let layout = try XCTUnwrap(ApplicationPreviewLayout(windows: [rect], displays: [screen], maxDimension: 800))
        let next = NativeProcessIdentity(pid: owner.pid, parent: 1, seconds: 43, microseconds: 0, executable: "/app")
        let original = ApplicationPreviewTarget(layout: layout, members: [1: owner])
        let replacement = ApplicationPreviewTarget(layout: layout, members: [1: next])
        XCTAssertEqual(replacement.change(from: original, interrupted: false), .updateFilter)
    }

    func testCrossDisplayUpdatesDoNotMixTilesFromDifferentSelections() throws {
        let screens = [
            ApplicationPreviewLayout.Display(id: 1, frame: CGRect(x: 0, y: 0, width: 800, height: 600), scale: 1),
            ApplicationPreviewLayout.Display(id: 2, frame: CGRect(x: 800, y: 0, width: 800, height: 600), scale: 1),
        ]
        let main = CGRect(x: 700, y: 50, width: 200, height: 100)
        let layout = try XCTUnwrap(ApplicationPreviewLayout(windows: [main], displays: screens, maxDimension: 800))
        let original = ApplicationPreviewTarget(layout: layout, members: [1: owner])
        let popup = ApplicationPreviewTarget(layout: layout, members: [1: owner, 2: owner])
        XCTAssertEqual(popup.change(from: original, interrupted: false), .replaceStreams)
        XCTAssertEqual(popup.change(from: popup, interrupted: false), .none)
    }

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
