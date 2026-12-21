// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics
import Foundation
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeDirectedPointerTimingTests: XCTestCase {
    func testOnlyWindowDirectedTrackingUsesTheBoundedStepTimer() async throws {
        let app = NativeDragSession.Scope(session: "s", instance: "a", rootWindow: "w", surface: "v")
        for scope in [app, .global] {
            let start = DispatchTime.now()
            var waits = [Int]()
            try await scope.waitForTracking { duration in
                waits.append(duration)
                try await NativeDirectedInputDelay.wait(duration)
            }
            XCTAssertEqual(waits, scope.isGlobal ? [] : [12])
            XCTAssertGreaterThanOrEqual(DispatchTime.now(), start + .milliseconds(12))
        }
    }

    func testOnlyTheRequestedWindowLeftPairGetsAPreciseReleaseAndCancellationStillOwnsItsUp() async throws {
        enum Mode: CaseIterable { case single, double, right, screen, explicit, auxiliary, preparation, custom, cancelled }
        for mode in Mode.allCases {
            let point = CGPoint(x: 24, y: 36)
            let intent = try NativePointerIntent(
                unit: "pointer_sequence", kind: "click",
                parameters: ["x": point.x, "y": point.y, "button": mode == .right ? "right" : "left",
                             "count": mode == .double ? 2 : 1], foreground: false, screen: mode == .screen)
            let sequence = try NativePointerEvents(
                request: intent, from: point, to: nil, viewport: CGSize(width: 100, height: 80),
                source: Input.source(), windowID: mode == .screen ? nil : 827, positionBeforeGesture: false)
            var posted = [CGEventType](), waits = [Int](), deliveries = 0
            let custom: (@MainActor (Duration) async throws -> Void)?
            if mode == .custom { custom = { _ in } } else { custom = nil }
            let track: ((String) throws -> Void)?
            if mode == .auxiliary { track = nil } else { track = { _ in } }
            do {
                try await NativeInputAuthorization.$globalInputRequested.withValue(mode == .explicit) {
                    try await NativeInputActivity.$stage.withValue(mode == .preparation ? .preparation : .input) {
                        try await sequence.deliver(
                            check: { _, _ in }, post: { event, _ in posted.append(event.type) },
                            canRelease: { true }, skipped: { XCTFail("release skipped") }, onDispatch: {}, onPosted: {},
                            willPostPointerPreparation: track, onPairedGestureDelivered: { deliveries += 1 },
                            waitPrecisely: { delay in
                                XCTAssertEqual(posted, [.leftMouseDown])
                                waits.append(delay)
                                if mode == .cancelled { throw CancellationError() }
                                let start = DispatchTime.now()
                                try await NativeDirectedInputDelay.wait(delay)
                                XCTAssertGreaterThanOrEqual(DispatchTime.now(), start + .milliseconds(25))
                            }, sleep: custom)
                    }
                }
                XCTAssertNotEqual(mode, .cancelled)
            } catch is CancellationError { XCTAssertEqual(mode, .cancelled) }
            XCTAssertEqual(waits, mode == .single || mode == .cancelled ? [25] : [])
            let pair: [CGEventType] = mode == .right ? [.rightMouseDown, .rightMouseUp] : [.leftMouseDown, .leftMouseUp]
            XCTAssertEqual(posted.filter { $0 != .mouseMoved }, mode == .double ? pair + pair : pair)
            XCTAssertEqual(deliveries, 1)
        }
    }

    func testAddressedHoverKeepsItsDelayBeforeTheFinalCheckAndNeverPressesAfterFailure() async throws {
        enum Mode: CaseIterable { case ordinary, modal, cancel, preparing, explicit, double, right }
        struct Modal: Error {}
        for mode in Mode.allCases {
            let point = CGPoint(x: 24, y: 36)
            let request = try NativePointerIntent(
                unit: "pointer_sequence", kind: "click",
                parameters: ["x": point.x, "y": point.y, "button": mode == .right ? "right" : "left",
                             "count": mode == .double ? 2 : 1], foreground: false)
            let sequence = try NativePointerEvents(
                request: request, from: point, to: nil, viewport: CGSize(width: 100, height: 80),
                source: Input.source(), windowID: 827)
            var events = [CGEventType](), waits = [Int](), ready = 0
            let requested = mode == .ordinary || mode == .cancel || mode == .modal
            do {
                try await NativeInputActivity.$stage.withValue(mode == .preparing ? .preparation : .input) {
                    try await NativeInputAuthorization.$globalInputRequested.withValue(mode == .explicit) {
                        try await sequence.deliver(
                            check: { _, _ in
                                if events == [.mouseMoved] {
                                    if requested { XCTAssertEqual(waits, [15]) }
                                    if mode == .modal { throw Modal() }
                                }
                            }, post: { event, _ in events.append(event.type) }, canRelease: { true },
                            skipped: { XCTFail("missing release") }, onDispatch: { ready += 1 }, onPosted: {},
                            willPostPointerPreparation: { _ in }, waitPrecisely: { delay in
                                waits.append(delay)
                                if delay == 15 {
                                    XCTAssertEqual(events, [.mouseMoved])
                                    if mode == .cancel { throw CancellationError() }
                                    let start = DispatchTime.now()
                                    try await NativeDirectedInputDelay.wait(delay)
                                    XCTAssertGreaterThanOrEqual(DispatchTime.now(), start + .milliseconds(15))
                                }
                            })
                    }
                }
                XCTAssertFalse(mode == .cancel || mode == .modal)
            } catch is Modal { XCTAssertEqual(mode, .modal) }
            catch is CancellationError { XCTAssertEqual(mode, .cancel) }
            XCTAssertEqual(waits.filter { $0 == 15 }.count, requested ? 1 : 0)
            if mode == .modal || mode == .cancel {
                XCTAssertEqual(events, [.mouseMoved])
                XCTAssertEqual(ready, 0)
            } else if mode == .ordinary {
                XCTAssertEqual(events, [.mouseMoved, .leftMouseDown, .leftMouseUp])
                XCTAssertEqual(waits, [15, 25])
                XCTAssertEqual(ready, 1)
            }
        }
    }
}
