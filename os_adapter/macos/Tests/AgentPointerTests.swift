// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import QuartzCore
import XCTest

@testable import ComputerUseDriver

final class AgentPointerTests: XCTestCase {
    func testPaperAndTranslucentHaloAtBothDisplayScales() throws {
        for scale in [1, 2] {
            let size = Int(ceil(AgentPointerAssets.size.width)) * scale
            let context = try XCTUnwrap(CGContext(
                data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: size * 4,
                space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
            context.scaleBy(x: CGFloat(scale), y: CGFloat(scale))
            AgentPointerAssets.draw(in: context)
            let pixels = try XCTUnwrap(context.data).assumingMemoryBound(to: UInt8.self)
            func alpha(_ x: Int, _ y: Int) -> UInt8 { pixels[(y * size + x) * scale * 4 + 3] }
            XCTAssertEqual(alpha(0, 0), 0)
            XCTAssertGreaterThan(alpha(11, 25), 0)
            XCTAssertLessThan(alpha(11, 25), 128)
            XCTAssertEqual(alpha(25, 25), 255)
        }
    }

    @MainActor func testRightDoubleClickHasTwoPulsesAndCancellationRemovesBoth() throws {
        let view = AgentPointerAppearance()
        view.moveTo(CGPoint(x: 80, y: 90), animated: false)
        view.click(count: 2, button: "right")
        let layers = try XCTUnwrap(view.layer.sublayers?.first?.sublayers)
        let rings = layers.compactMap { $0 as? CAShapeLayer }.filter { $0.animation(forKey: "feedback") != nil }
        XCTAssertEqual(rings.count, 2)
        XCTAssertTrue(rings.allSatisfy { $0.strokeColor == AgentPointerAssets.feedbackSecondaryColor })
        XCTAssertEqual(view.layer.position, CGPoint(x: 80, y: 90))
        view.cancelFeedback()
        XCTAssertTrue(rings.allSatisfy { $0.animation(forKey: "feedback") == nil })
        view.setReducedMotion(true)
        view.click(count: 2)
        XCTAssertTrue(rings.allSatisfy { $0.animation(forKey: "feedback") == nil })
    }

    func testHoldSurvivesOperationBoundaryAndEndsOnlyForTheOwningGesture() {
        var hold = AgentPointerHold()
        let point = CGPoint(x: 10, y: 20)
        hold.begin(7, at: point, now: 2)
        hold.move(7, to: point)
        XCTAssertEqual(hold.state(at: 2.1), .pressed)
        XCTAssertEqual(hold.state(at: 3), .holding)
        hold.move(7, to: .zero)
        XCTAssertEqual(hold.state(at: 3.5), .dragging)
        XCTAssertFalse(hold.end(6))
        XCTAssertTrue(hold.end(7))
        XCTAssertNil(hold.state(at: 4))
    }
}
