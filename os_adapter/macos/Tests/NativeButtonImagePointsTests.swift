// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import XCTest
@testable import ComputerUseDriver

final class NativeButtonImagePointsTests: XCTestCase {
    func testImagePointRequiresOwnedHitAndCannotRequestForeground() throws {
        typealias Hit = NativeElementHitSelection
        let point = Hit.Candidate(point: CGPoint(x: 12, y: 7), source: .imageInterior)
        let center = Hit.Candidate(point: CGPoint(x: 40, y: 30), source: .center)
        for relation: NativeElementHitEvidence.Relation in [.windowRoot, .otherControl, .otherWindow, .tabDragContextOverHeader] {
            let query: (Hit.Candidate) -> Hit.Observation<String> = { candidate in
                .init(evidence: .result(.success, relation: candidate == center ? .target : relation),
                      hit: candidate == center ? "button" : "other", foreground: false)
            }
            let rejected = try XCTUnwrap(Hit.select([point], canContinue: { _ in true }, query: query))
            XCTAssertEqual(rejected.basis, .rejected)
            XCTAssertEqual(Hit.preparation(rejected), .unavailable)
            let other = try XCTUnwrap(Hit.select([point, center], canContinue: { _ in true }, query: query))
            XCTAssertEqual(other.basis, .exactHit)
            XCTAssertEqual(other.candidate, center)
        }
    }

    func testOffAxisPartsAreInsideComponentsAndMappedBackToTheWindow() throws {
        // Different colour patches in the crop, plus an unrelated window-edge strip.
        let width = 260, height = 90
        let space = CGColorSpaceCreateDeviceRGB()
        let context = try XCTUnwrap(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
            bytesPerRow: width * 4, space: space, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        context.setFillColor(gray: 0.8, alpha: 1)
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        context.setFillColor(gray: 0.5, alpha: 1)
        for rect in [CGRect(x: 112, y: 70, width: 8, height: 6), CGRect(x: 207, y: 20, width: 12, height: 7),
                     CGRect(x: 0, y: 0, width: 9, height: height)] { context.fill(rect) }
        let image = try XCTUnwrap(context.makeImage())
        let window = CGRect(x: -100, y: 42, width: 520, height: 180)
        let points = NativeButtonImagePoints.candidates(image, window: window, visible: window)
        XCTAssertEqual(points.count, 2)
        XCTAssertTrue(points.contains(where: { CGRect(x: 124, y: 70, width: 16, height: 12).contains($0) }))
        XCTAssertTrue(points.contains(where: { CGRect(x: 314, y: 168, width: 24, height: 14).contains($0) }))
        let cropped = NativeButtonImagePoints.candidates(image, window: window,
            visible: CGRect(x: 300, y: 150, width: 90, height: 60))
        XCTAssertEqual(cropped.count, 1)
        XCTAssertTrue(cropped.allSatisfy({ CGRect(x: 314, y: 168, width: 24, height: 14).contains($0) }))
    }
}
