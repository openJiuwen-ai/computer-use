// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import XCTest
@testable import ComputerUseDriver

final class NativeForegroundListRevealTests: XCTestCase {
    @MainActor func testClippedChoiceAbovePopupCannotClickTheOpener() async throws {
        let viewport = CGRect(x: 240, y: 180, width: 120, height: 240)
        var row = CGRect(x: 240, y: 148, width: 120, height: 30)
        let opener = row
        var steps = 0
        let at = try await NativeForegroundListViewport.reveal(
            check: {}, sample: { .init(row: row, viewport: viewport) },
            scroll: { sample, direction, pages in
                XCTAssertEqual(direction, "up")
                XCTAssertGreaterThan(pages, 0)
                XCTAssertTrue(viewport.contains(sample.anchor))
                steps += 1
                row.origin.y = 245
            })
        XCTAssertEqual(steps, 1)
        XCTAssertFalse(opener.contains(at))
        XCTAssertEqual(at, CGPoint(x: 300, y: 260))
    }

    @MainActor func testPartiallyVisibleRowUsesOnlyTheExposedSliceWithoutScrolling() async throws {
        let viewport = CGRect(x: 0, y: 100, width: 160, height: 160)
        let row = CGRect(x: 0, y: 75, width: 160, height: 30)
        let at = try await NativeForegroundListViewport.reveal(
            check: {}, sample: { .init(row: row, viewport: viewport) },
            scroll: { _, _, _ in XCTFail("visible slice should be enough") })
        XCTAssertEqual(at, CGPoint(x: 80, y: 102.5))
    }

    @MainActor func testRemeasuresDistanceAndPositionAfterEachWheel() async throws {
        let viewport = CGRect(x: 30, y: 40, width: 200, height: 160)
        var row = CGRect(x: 30, y: 780, width: 160, height: 32)
        var distances = [Double]()
        let at = try await NativeForegroundListViewport.reveal(
            check: {}, sample: { .init(row: row, viewport: viewport) },
            scroll: { sample, direction, pages in
                XCTAssertEqual(direction, "down")
                XCTAssertEqual(sample.row, row)
                distances.append(pages)
                row.origin.y = distances.count == 1 ? 304 : 144
            })
        XCTAssertEqual(distances, [3, 1.25])
        XCTAssertEqual(at, CGPoint(x: 110, y: 160))
    }

    @MainActor func testStationaryListNeverRepeatsWheelOrReturnsOldPoint() async throws {
        let viewport = CGRect(x: 0, y: 0, width: 120, height: 120)
        var steps = 0
        do {
            _ = try await NativeForegroundListViewport.reveal(
                check: {}, sample: { .init(row: viewport.offsetBy(dx: 120, dy: 0), viewport: viewport) },
                scroll: { _, direction, _ in
                    XCTAssertEqual(direction, "right")
                    steps += 1
                })
            XCTFail("the list did not move")
        } catch let error as DriverError { XCTAssertEqual(error.code, .inputUnavailable) }
        XCTAssertEqual(steps, 1)
    }

    @MainActor func testRepeatedTinyAdvancesStillHaveAStepLimit() async throws {
        let viewport = CGRect(x: 0, y: 0, width: 120, height: 120)
        var steps = 0
        do {
            _ = try await NativeForegroundListViewport.reveal(
                check: {}, sample: {
                    .init(row: viewport.offsetBy(dx: -600 + CGFloat(steps), dy: 0), viewport: viewport)
                },
                scroll: { _, direction, _ in
                    XCTAssertEqual(direction, "left")
                    steps += 1
                })
            XCTFail("a distant item is still clipped")
        } catch let error as DriverError { XCTAssertEqual(error.code, .inputUnavailable) }
        XCTAssertEqual(steps, 8)
    }

    @MainActor func testCancellationAfterWheelStopsBeforeClick() async throws {
        let viewport = CGRect(x: 0, y: 0, width: 120, height: 120)
        var steps = 0
        do {
            _ = try await NativeForegroundListViewport.reveal(
                check: { if steps > 0 { throw CancellationError() } },
                sample: { .init(row: viewport.offsetBy(dx: 0, dy: steps == 0 ? 130 : 0), viewport: viewport) },
                scroll: { _, _, _ in steps += 1 })
            XCTFail("cancelled click returned a point")
        } catch is CancellationError {}
        XCTAssertEqual(steps, 1)
    }
}
