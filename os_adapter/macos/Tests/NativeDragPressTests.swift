// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeDragPressTests: XCTestCase {
    func testHoverRechecksOriginalMemberEvenWhenTheWindowDidNotMove() throws {
        func mapping(_ id: CGWindowID, owner: pid_t = 101, x: CGFloat = 0) -> WindowGeometry.WindowMapping {
            .init(id: id, pid: owner, frame: CGRect(x: x, y: 40, width: 240, height: 100),
                  title: nil, width: 240, height: 100)
        }
        let host = mapping(1), receiver = mapping(2, owner: 202)
        let original = NativeAppDragUnit.Press(host: host, receiver: receiver, point: CGPoint(x: 48, y: 65))
        let moved = CGPoint(x: 144, y: 65)
        let refreshed = try original.refreshed {
            .init(host: host, receiver: receiver, point: moved)
        }
        XCTAssertEqual(refreshed.point, moved)
        XCTAssertThrowsError(try original.refreshed {
            throw DriverError("hidden original", code: .inputUnavailable)
        }) { XCTAssertEqual(($0 as? DriverError)?.code, .inputUnavailable) }
        let shifted = mapping(2, owner: 202, x: 96)
        for (window, target) in [(mapping(3), shifted), (host, mapping(2)), (host, mapping(3, owner: 202))] {
            XCTAssertThrowsError(try original.refreshed {
                .init(host: window, receiver: target, point: moved)
            }) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
        }
    }

    func testWindowRowAloneCannotConfirmTheImageAfterAHover() throws {
        func window(_ offset: CGFloat, extra: CGFloat = 0) -> WindowGeometry.WindowMapping {
            .init(id: 41, pid: 10, frame: CGRect(x: 167 + offset, y: 50, width: 600 + extra, height: 200),
                  title: nil, width: 600, height: 200)
        }
        let previous = window(0), pixel = CGPoint(x: 152, y: 75)
        let initial = NativeAppDragUnit.Press(host: previous, receiver: previous, point: CGPoint(x: 319, y: 125))
        func resolve(_ current: WindowGeometry.WindowMapping) throws -> NativeAppDragUnit.Press {
            try initial.refreshed {
                let point = try NativeCapturedPointerPlan.resolve(original: previous, current: current).point(pixel)
                return .init(host: current, receiver: current, point: point)
            }
        }
        XCTAssertEqual(try resolve(window(0)).point, initial.point)
        XCTAssertEqual(try resolve(window(96)).point, CGPoint(x: 415, y: 125))
        XCTAssertThrowsError(try resolve(window(96, extra: 40))) { XCTAssertTrue($0 is ObservationChanged) }
    }

    func testHeldPreviewUsesTheLocalFrameAtDispatchAndNeverAServiceFrame() {
        func mapping(_ id: CGWindowID, _ pid: pid_t, _ x: CGFloat) -> WindowGeometry.WindowMapping {
            .init(id: id, pid: pid, frame: CGRect(x: x, y: 40, width: 420, height: 180),
                  title: nil, width: 420, height: 180)
        }
        let host = mapping(1, 101, -96), live = mapping(1, 101, 0)
        let point = CGPoint(x: 112, y: 74)
        let press = NativeAppDragUnit.Press(host: host, receiver: host, point: CGPoint(x: 20, y: 70))
        for current in [host, live] {
            let preview = press.previewWindow(at: current)
            let offset = CGPoint(x: point.x - preview.frame.minX, y: point.y - preview.frame.minY)
            XCTAssertEqual(AgentPointerGeometry.restingPoint(offset: offset, in: current.frame), point)
        }
        for service in [mapping(2, 101, 218), mapping(1, 202, 218), mapping(2, 202, 218)] {
            let remote = NativeAppDragUnit.Press(host: host, receiver: service, point: press.point)
            XCTAssertEqual(remote.previewWindow(at: service).frame, host.frame)
        }
    }

    func testApplicationDragPreviewFollowsTheActualButtonPhase() throws {
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        for type in [CGEventType.mouseMoved, .leftMouseDown, .leftMouseDragged, .leftMouseUp] {
            let packet = try NativeAppDragEvents.event(type, at: .zero, source: source, window: 41)
            let pressed = type == .leftMouseDown || type == .leftMouseDragged
            XCTAssertEqual(packet.getDoubleValueField(.mouseEventPressure), pressed ? 1 : 0)
            XCTAssertEqual(NativeAppDragEvents.buttonDown(for: packet.type), pressed)
        }
    }

    func testRejectedDirectedHoverDoesNotReportAPartialPress() async throws {
        let directed = NativeDragSession.Scope(session: "s", instance: "i", rootWindow: "w", surface: "v")
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        for scope in [directed, .global] {
            for stopAt in [CGEventType.mouseMoved, .leftMouseDown] {
                let session = NativeDragSession()
                var events = [CGEventType](), releases = 0, dispatches = 0
                var stages = [NativeInputActivity.Stage]()
                let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
                do {
                    try await session.begin(
                        parameters: ["gestureId": UUID().uuidString, "x": 15, "y": 20, "timeoutMs": 5000],
                        source: source, takeDesktop: { { releases += 1 } },
                        check: {
                            if events.last == stopAt { throw DriverError("target changed", code: .staleTarget) }
                        }, onDispatch: {
                            dispatches += 1
                            receipt.dispatch = "unknown"
                        }, post: { event in
                            stages.append(NativeInputActivity.stage)
                            events.append(event.type)
                        }, postRelease: { _ in },
                        onPosted: receipt.recordAccepted, scope: scope, prepareDirectedHover: {
                            try NativeAppDragUnit.prepareHover(receipt: receipt, post: $0)
                        })
                    XCTFail("The live target check should fail")
                } catch let error as DriverError {
                    XCTAssertEqual(error.code, .staleTarget)
                    receipt.recordFailure(error)
                }
                let pressed = stopAt == .leftMouseDown
                let requested = scope.isGlobal || pressed
                XCTAssertEqual(stages.first, scope.isGlobal ? .input : .preparation)
                XCTAssertEqual(receipt.preparation, scope.isGlobal ? [] : ["window-directed hover before drag"])
                XCTAssertEqual(receipt.nonRepeatablePreparation, !scope.isGlobal)
                if pressed { XCTAssertEqual(stages.dropFirst().first, .input) }
                XCTAssertEqual(dispatches, requested ? 1 : 0)
                XCTAssertEqual(receipt.dispatch, requested ? "partial" : "notDispatched")
                XCTAssertEqual(receipt.acceptedCount, (scope.isGlobal ? 1 : 0) + (pressed ? 1 : 0))
                XCTAssertEqual(events, pressed ? [.mouseMoved, .leftMouseDown, .leftMouseUp] : [.mouseMoved])
                XCTAssertEqual(releases, 1)
            }
        }
    }

    func testOnlyDirectedInputCanRebaseItsPressAndImmediateRelease() async throws {
        let directed = NativeDragSession.Scope(session: "s", instance: "i", rootWindow: "w", surface: "v")
        for scope in [NativeDragSession.Scope.global, directed] {
            let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
            let session = NativeDragSession()
            let id = UUID().uuidString
            let expected = scope.isGlobal ? CGPoint(x: 15, y: 20) : CGPoint(x: -82, y: 154)
            var gestures = [CGEventType](), points = [CGPoint](), reads = 0
            try await session.begin(
                parameters: ["gestureId": id, "x": 15, "y": 20, "timeoutMs": 5000],
                source: source, takeDesktop: { {} }, check: {}, onDispatch: {},
                post: { event in
                    gestures.append(event.type)
                    points.append(event.location)
                }, postRelease: { _ in }, onPosted: {}, scope: scope, resolvePress: {
                    reads += 1
                    return CGPoint(x: -82, y: 154)
                })
            _ = try await session.end(parameters: ["gestureId": id], onDispatch: {}, onPosted: {}, scope: scope)
            XCTAssertEqual(reads, scope.isGlobal ? 0 : 1)
            XCTAssertEqual(gestures, [.mouseMoved, .leftMouseDown, .leftMouseDragged, .leftMouseUp])
            XCTAssertEqual(points, [CGPoint(x: 15, y: 20), expected, expected, expected])
        }
    }

    func testDirectedPressFollowsOnlyPrePressTranslationOfTheOriginalWindow() async throws {
        enum Change { case none, before, after, resize }
        let original = WindowGeometry.WindowMapping(
            id: 12, pid: 101, frame: CGRect(x: 10, y: 40, width: 240, height: 100),
            title: nil, width: 480, height: 200)
        let pixel = CGPoint(x: 76, y: 48)
        for change in [Change.none, .before, .after, .resize] {
            let session = NativeDragSession()
            let scope = NativeDragSession.Scope(session: "s", instance: "i", rootWindow: "w", surface: "v")
            let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
            let id = UUID().uuidString
            let parameters: [String: Any] = ["gestureId": id, "x": 48, "y": 64, "timeoutMs": 5000]
            var events = [CGEventType](), points = [CGPoint](), deltas = [Int64]()
            var live = original, refreshed = 0, released = 0
            func post(_ event: CGEvent) {
                events.append(event.type)
                points.append(event.location)
                deltas.append(event.getIntegerValueField(.mouseEventDeltaX))
                if (change == .before || change == .resize) && event.type == .mouseMoved
                    || change == .after && event.type == .leftMouseDown
                {
                    var frame = original.frame
                    frame.origin.x += 96
                    if change == .resize { frame.size.width += 40 }
                    live = .init(id: original.id, pid: original.pid, frame: frame, title: nil,
                                 width: original.width, height: original.height)
                }
            }
            do {
                try await session.begin(
                    parameters: parameters, source: source, takeDesktop: { { released += 1 } },
                    check: {}, onDispatch: {}, post: post, postRelease: { _ in }, onPosted: {},
                    scope: scope, makeEvent: { type, point, source in
                        try NativeAppDragEvents.event(type, at: point, source: source, window: original.id)
                    }, windowID: original.id, resolvePress: {
                        refreshed += 1
                        return try NativeCapturedPointerPlan.resolve(original: original, current: live).point(pixel)
                    })
            } catch is ObservationChanged where change == .resize {
                XCTAssertEqual(events, [.mouseMoved])
                XCTAssertEqual(refreshed, 1)
                XCTAssertEqual(released, 1)
                continue
            }
            let expected = CGPoint(x: change == .before ? 144 : 48, y: 64)
            XCTAssertNotEqual(change, .resize)
            XCTAssertEqual(points, [CGPoint(x: 48, y: 64), expected, expected])
            let state = try session.state(["gestureId": id])
            XCTAssertEqual(state["position"] as? [String: Double], ["x": expected.x, "y": expected.y])
            XCTAssertEqual(refreshed, 1)
            let end = CGPoint(x: expected.x + 7, y: expected.y)
            try await session.move(
                parameters: ["gestureId": id, "x": end.x, "y": end.y], check: {}, onDispatch: {}, onPosted: {},
                scope: scope, windowID: original.id)
            _ = try await session.end(parameters: ["gestureId": id], onDispatch: {}, onPosted: {}, scope: scope)
            XCTAssertEqual(events, [.mouseMoved, .leftMouseDown, .leftMouseDragged, .leftMouseDragged, .leftMouseUp])
            XCTAssertEqual(points.suffix(2), [end, end])
            XCTAssertEqual(deltas, [0, 0, 0, 7, 0])
            XCTAssertEqual(released, 1)
        }
    }
}
