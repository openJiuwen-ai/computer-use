// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import ScreenCaptureKit
import XCTest
@testable import ComputerUseDriver

final class DesktopCaptureTests: XCTestCase {
    private let displays = (1...3).map {
        DesktopGeometry.Display(
            id: CGDirectDisplayID($0), frame: CGRect(x: 10 * $0, y: 0, width: 10, height: 10),
            pixelsWide: 10, pixelsHigh: 10, rotation: 0)
    }

    func testDisplayForWindowUsesGlobalPointsAcrossScaledDisplays() throws {
        let primary = DesktopGeometry.Display(id: 2, frame: CGRect(x: 0, y: 0, width: 1600, height: 900),
                                              pixelsWide: 3200, pixelsHigh: 1800, rotation: 0)
        let other = DesktopGeometry.Display(id: 1, frame: CGRect(x: -1920, y: -100, width: 1920, height: 1080),
                                            pixelsWide: 1920, pixelsHigh: 1080, rotation: 0)
        let geometry = try DesktopGeometry([primary, other])
        func selected(_ x: Int) -> CGDirectDisplayID {
            geometry.display(for: CGRect(x: x, y: 10, width: 1000, height: 700), primary: 2).id
        }
        XCTAssertEqual(selected(-600), 1)
        XCTAssertEqual(selected(-500), 2)
        XCTAssertEqual(selected(-300), 2)
        XCTAssertEqual(selected(2000), 2)
        XCTAssertEqual(geometry.display(for: nil, primary: 2).id, 2)
    }

    @MainActor func testNativeRefusalAfterOneDisplayDiscardsTheBatchAndStopsFurtherCapture() async throws {
        for code in [SCStreamError.Code.userDeclined, .userStopped] {
            let refusal = NSError(
                domain: SCStreamErrorDomain, code: code.rawValue,
                userInfo: [NSLocalizedDescriptionKey: "Native refusal \(code.rawValue)"])
            var requested = [CGDirectDisplayID]()
            var composed: Set<CGDirectDisplayID>?

            do {
                composed = try await DesktopCapture.captureDisplays(displays) { display in
                    requested.append(display.id)
                    if display.id == 2 { throw refusal }
                }.captured
                XCTFail("the desktop capture must exit on the native refusal")
            } catch let error as WindowCaptureRefused {
                XCTAssertEqual(error.code, .desktopUnavailable)
                XCTAssertEqual(error.description, refusal.localizedDescription)
            }

            XCTAssertEqual(requested, [1, 2])
            XCTAssertNil(composed, "pixels drawn before the refusal must not become a partial desktop image")
        }
    }

    @MainActor func testLocalDisplayFailuresStillPermitAUsefulPartialDesktopCapture() async throws {
        let localFailures = [
            NSError(domain: SCStreamErrorDomain, code: SCStreamError.Code.noCaptureSource.rawValue),
            NSError(domain: "OtherDisplayError", code: SCStreamError.Code.userDeclined.rawValue)
        ]
        for failure in localFailures {
            var requested = [CGDirectDisplayID]()
            let result = try await DesktopCapture.captureDisplays(displays) { display in
                requested.append(display.id)
                if display.id == 2 { throw failure }
            }
            XCTAssertEqual(requested, [1, 2, 3])
            XCTAssertEqual(result.captured, [1, 3])
            XCTAssertEqual(result.failures, [2: String(describing: failure)])
        }
    }
}
