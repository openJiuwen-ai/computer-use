// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePointerSettlementTests: XCTestCase {
    func testPromptDeliveryKeepsTheLeaseForTheWholeIntervalEvenAfterCancellation() async throws {
        enum Mode: CaseIterable { case directed, screen, explicit, auxiliary, preparation, interrupted }
        for mode in Mode.allCases {
            let point = CGPoint(x: 25, y: 31)
            let request = try NativePointerIntent(
                unit: "pointer_sequence", kind: "click",
                parameters: ["x": point.x, "y": point.y, "button": "left", "count": 1],
                foreground: false, screen: mode == .screen)
            let sequence = try NativePointerEvents(
                request: request, from: point, to: nil, viewport: CGSize(width: 100, height: 80),
                source: Input.source(), windowID: mode == .screen ? nil : 827, positionBeforeGesture: false)
            var waits = [Int]()
            let started = DispatchTime.now()
            await NativeInputAuthorization.$globalInputRequested.withValue(mode == .explicit) {
                await NativeInputActivity.$stage.withValue(mode == .preparation ? .preparation : .input) {
                    await sequence.settleDelivery(requested: mode != .auxiliary) { ms in
                        waits.append(ms)
                        if mode == .interrupted { throw CancellationError() }
                        try await NativeDirectedInputDelay.wait(ms)
                    }
                }
            }
            XCTAssertGreaterThanOrEqual(DispatchTime.now(), started + .milliseconds(30))
            XCTAssertEqual(waits, mode == .directed || mode == .interrupted ? [30] : [])
        }
    }

    func testOnlyAReleasedDirectedDragOwesTheRemainingInterval() async throws {
        for directed in [false, true] {
            let pair = NativeDragPair(postRelease: { _ in })
            await pair.settle(directed: directed) { _ in XCTFail("no release") }
            let source = try Input.source()
            func event(_ type: CGEventType) throws -> CGEvent {
                try XCTUnwrap(CGEvent(mouseEventSource: source, mouseType: type,
                                      mouseCursorPosition: CGPoint(x: 10, y: 20), mouseButton: .left))
            }
            var posted = [CGEventType]()
            try pair.press(event(.leftMouseDown), release: event(.leftMouseUp),
                           timeout: 2, post: { posted.append($0.type) }, onExpiry: {})
            var waits = [Int]()
            let start = DispatchTime.now()
            XCTAssertTrue(pair.release(post: { posted.append($0.type) }))
            await pair.settle(directed: directed) { ms in
                waits.append(ms)
                throw CancellationError()
            }
            XCTAssertGreaterThanOrEqual(DispatchTime.now(), start + .milliseconds(30))
            XCTAssertEqual(posted, [.leftMouseDown, .leftMouseUp])
            XCTAssertEqual(waits.count, directed ? 1 : 0)
            if let ms = waits.first { XCTAssertTrue((1...30).contains(ms)) }
            await pair.settle(directed: directed) { _ in XCTFail("already settled") }
        }
    }

    func testUndeliveredReleaseAndAlreadyExpiredIntervalNeedNoExtraHold() async throws {
        let pair = NativeDragPair(dispatchedRelease: { _ in false })
        let source = try Input.source()
        func event(_ type: CGEventType) throws -> CGEvent {
            try XCTUnwrap(CGEvent(mouseEventSource: source, mouseType: type,
                                  mouseCursorPosition: CGPoint(x: 10, y: 20), mouseButton: .left))
        }
        try pair.press(event(.leftMouseDown), release: event(.leftMouseUp),
                       timeout: 2, post: { _ in }, onExpiry: {})
        XCTAssertTrue(pair.release())
        XCTAssertEqual(pair.snapshot().releaseDispatch, "notDispatched")
        await pair.settle(directed: true) { _ in XCTFail("release was not dispatched") }
        await NativeDirectedInputDelay.settleDelivery(
            prompt: true, since: .now() - .milliseconds(31)
        ) { _ in XCTFail("the delivery interval has already elapsed") }
    }
}
