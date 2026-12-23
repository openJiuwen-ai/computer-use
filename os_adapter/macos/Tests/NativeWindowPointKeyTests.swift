// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeWindowPointKeyTests: XCTestCase {
    func testOnlyTheCompleteWindowPointKeyReachesTheOriginalCapture() throws {
        let execution = NativeExecution(
            state: NativeDesktopState(), session: "session", cancelActive: {}, cancelForSharingStop: {})
        let target = try NativeTarget(["session": "session", "instance": "owner", "rootWindow": "window",
                                       "surface": "document", "node": NSNull(), "capture": "expired"]).wire
        func resolve(_ args: [String: Any], expecting code: FailureCode) throws {
            let request = try NativeBeginRequest([
                "mode": "write", "target": target, "intent": ["kind": "key", "parameters": args]
            ])
            XCTAssertThrowsError(try ResolveNativeResourceTargetPass.run(request, access: execution.resourceAccess)) {
                XCTAssertEqual(($0 as? DriverError)?.code, code)
            }
        }
        try resolve(["key": "Tab", "at": ["x": 1, "y": 2]], expecting: .snapshotExpired)
        try resolve(["key": "Tab"], expecting: .invalidRequest)
        try resolve(["key": "Tab", "at": ["x": 1]], expecting: .invalidRequest)
        try resolve(["key": "Tab", "at": ["x": -1, "y": 2]], expecting: .invalidRequest)
    }

    func testOnlyTheImageKeyDefersTheLiveScopeUntilAfterTheLease() throws {
        let execution = NativeExecution(state: .init(), session: "session", cancelActive: {}, cancelForSharingStop: {})
        let target = try NativeTarget(["session": "session", "instance": "owner", "rootWindow": "window",
                                       "surface": "document", "node": NSNull(), "capture": "delivered"]).wire
        // The mapping is still retained, but its original working scope is no
        // longer registered. It may be identified, never used for dispatch.
        // An unregistered command-line test process need not have a live
        // NSRunningApplication.current. Never depend on the host desktop.
        final class Owner: NSRunningApplication, @unchecked Sendable {
            var ended = false
            override var isTerminated: Bool { ended }
        }
        let owner = Owner()
        let surface = NativeDirectory.Surface(
            owner: owner, window: "window", scope: "document", parent: nil, element: nil, native: nil)
        let entry = NativeCapture.Entry(binding: target, surface: surface, screen: WindowCapture(),
                                        mapping: mapping, windowAttributes: [:])
        let access = execution.resourceAccess
        access.scopes.captures.register(entry, id: "delivered", retainedCaptures: nil)
        func resolve(_ target: [String: Any], key: Bool = true) throws -> NativeResourceTarget {
            let args: [String: Any] = key
                ? ["key": "Tab", "at": ["x": 3, "y": 4]]
                : ["x": 3, "y": 4, "count": 1, "button": "left"]
            let request = try NativeBeginRequest([
                "mode": "write", "target": target, "intent": ["kind": key ? "key" : "click", "parameters": args]
            ])
            return try ResolveNativeResourceTargetPass.run(request, access: access)
        }
        for field in ["rootWindow", "session"] {
            var changed = target
            changed[field] = "other"
            XCTAssertThrowsError(try resolve(changed)) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
        }
        for (field, invalid) in ["node": "element", "surface": NSNull()] as [String: Any] {
            var changed = target
            changed[field] = invalid
            XCTAssertThrowsError(try resolve(changed)) { XCTAssertEqual(($0 as? DriverError)?.code, .invalidRequest) }
        }
        XCTAssertThrowsError(try resolve(target, key: false)) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
        let initial = try resolve(target)
        XCTAssertTrue(initial.visual)
        XCTAssertTrue(NSDictionary(dictionary: initial.initial).isEqual(to: target))
        XCTAssertThrowsError(try CheckNativeResourceBoundaryPass.run(initial, mode: "write", access: access)) {
            XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
        }
        owner.ended = true
        XCTAssertThrowsError(try resolve(target)) { XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget) }
    }

    private var mapping: WindowGeometry.WindowMapping {
        .init(id: 73, pid: 812, frame: CGRect(x: 30, y: 60, width: 300, height: 180),
              title: nil, width: 600, height: 360)
    }

    func testPartialLocalFocusReportsKeepTheSameAddressedReceiver() throws {
        let window = AXUIElementCreateApplication(812), child = AXUIElementCreateApplication(813)
        for missing in ["local", "owner", "window", "id"] {
            let state = NativeReceiverSnapshot(
                windowRoute: missing == "window" ? "unknown" : "yes",
                focus: ["owner", "window"].contains(missing) ? nil : child, ancestors: [], foreground: false,
                window: window, scopeRoute: "yes",
                focusedWindowRead: missing == "window" ? .unavailable(.cannotComplete) : .value(window),
                rawFocus: child, rawFocusOwner: missing == "owner" ? nil : window,
                rawLocalFocus: missing == "local" ? nil : true)
            let actual = NativeWindowPointKey.localReceiver(
                state, window: window, mapping: mapping, actualPID: { _ in 812 },
                windowID: { _ in missing == "id" ? nil : 73 })
            XCTAssertTrue(actual.map { CFEqual($0, child) } == true, missing)
        }
    }

    func testOnlyTheExactLocallyFocusedWindowOrItsRealResponderQualifies() throws {
        let window = AXUIElementCreateApplication(812), other = AXUIElementCreateApplication(813)
        for name in ["canvas", "child", "noFocus", "otherOwner", "otherWindow", "remote", "lost", "scope", "wid"] {
            let focus = name == "child" ? other : window
            let snapshot = NativeReceiverSnapshot(
                windowRoute: "yes", focus: name == "noFocus" ? nil : focus, ancestors: [], foreground: false,
                window: window, scopeRoute: name == "scope" ? "no" : "yes",
                focusedWindowRead: .value(name == "otherWindow" ? other : window),
                rawFocus: name == "noFocus" ? nil : focus, rawFocusOwner: name == "otherOwner" ? other : window,
                rawLocalFocus: name != "lost")
            let actual = NativeWindowPointKey.localReceiver(
                snapshot, window: window, mapping: mapping, actualPID: { _ in name == "remote" ? 813 : 812 },
                windowID: { _ in name == "wid" ? 74 : 73 })
            XCTAssertEqual(actual.map { CFEqual($0, focus) } ?? false, name == "canvas" || name == "child", name)
        }
    }

    func testLastEndpointQueryKeepsAPositionedWindowOrChildAndRejectsAnotherReceiver() throws {
        let root = AXUIElementCreateApplication(812), child = AXUIElementCreateApplication(813)
        let sibling = AXUIElementCreateApplication(814)
        for receiver in [root, child] {
            let window = mapping
            var query = NativeKeyboardRecipient.Queries()
            query.actualPID = { _ in window.pid }
            query.windowID = { _ in window.id }
            query.focusReport = { _ in .element(receiver) }
            let focus = NativeKeyboardRecipient.DispatchFocus()
            let target = try NativeKeyboardRecipient.resolve(window, using: query)
            let delivery = NativeKeyboardDelivery.process(target).followingLocalReceiver(focus)
            let endpoint = try XCTUnwrap(delivery.processRecipient)
            try focus.bindPositionedReceiver(.init(element: receiver, window: root))
            XCTAssertTrue(try endpoint.validateFocus(using: query).map { CFEqual($0, receiver) } == true)
            query.focusReport = { _ in .element(sibling) }
            XCTAssertThrowsError(try endpoint.validateFocus(using: query)) {
                XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
            }
            query.focusReport = { _ in .unavailable }
            query.fieldWindow = { _ in root }
            query.focusedWindow = { _ in root }
            query.fieldFocused = { _ in true }
            XCTAssertTrue(try endpoint.validateFocus(using: query).map { CFEqual($0, receiver) } == true)
            query.focusedWindow = { _ in sibling }
            XCTAssertThrowsError(try endpoint.validateFocus(using: query))
        }
    }

    func testPositioningIsOneWindowMoveAndNeverCountsAsAKeyDown() throws {
        let request = try NativeWindowPointKey(["key": "Tab", "at": ["x": 120, "y": 104]])
        let image = NativeCapturedPointerPlan(mapping: mapping)
        let point = try image.point(request.pixel)
        XCTAssertEqual(point, CGPoint(x: 90, y: 112))
        XCTAssertThrowsError(try image.point(CGPoint(x: 600, y: 0)))
        let move = try NativePointerEvents.windowPosition(point, windowID: mapping.id)
        XCTAssertEqual(move.type, .mouseMoved)
        XCTAssertEqual(move.location, point)
        XCTAssertEqual(move.getIntegerValueField(.mouseEventSubtype), 3)
        XCTAssertEqual(move.getDoubleValueField(.mouseEventPressure), 0)
        for field in [CGEventField.mouseEventNumber, .mouseEventClickState, .mouseEventDeltaX, .mouseEventDeltaY] {
            XCTAssertEqual(move.getIntegerValueField(field), 0)
        }
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        var calls = [String]()
        func post(_ event: CGEvent, _ window: WindowGeometry.WindowMapping, _ whereTo: CGPoint) {
            XCTAssertEqual(NativeInputActivity.stage, .preparation)
            XCTAssertTrue(receipt.nonRepeatablePreparation)
            XCTAssertEqual(window.id, mapping.id)
            XCTAssertEqual(whereTo, point)
            calls.append("move")
        }
        XCTAssertThrowsError(try request.positioning(
            receipt: receipt, check: { throw CancellationError() }, foregroundPointer: { _ in nil }, post: post).move())
        XCTAssertTrue(receipt.preparation.isEmpty)
        try request.positioning(receipt: receipt, check: { calls.append("scope"); return image },
                                foregroundPointer: { _ in nil }, post: post).move()
        XCTAssertEqual(calls, ["scope", "move"])
        XCTAssertEqual(receipt.dispatch, "notDispatched")
        XCTAssertEqual(receipt.preparation.count, 1)
        XCTAssertEqual(NativeInputActivity.stage, .input)
    }

    func testOnlyAnInterveningForegroundMoveRefreshesTheHoverBeforeTheFirstDown() throws {
        let request = try NativeWindowPointKey(["key": "A", "at": ["x": 120, "y": 104]])
        let image = NativeCapturedPointerPlan(mapping: mapping), point = try image.point(request.pixel)
        let start = CGPoint(x: 612, y: 393), panel = CGPoint(x: 282, y: 168), away = CGPoint(x: 608, y: 411)
        let cases: [(CGPoint?, CGPoint?, Bool)] = [
            (nil, nil, false), (nil, panel, false), (start, nil, false),
            (start, start, false), (start, point, false), (start, panel, true), (start, away, true)
        ]
        for (before, after, refresh) in cases {
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var user = before, receiver: CGPoint?, checks = 0
            let position = request.positioning(receipt: receipt, check: {
                checks += 1
                if checks == 2 {
                    user = after
                    if before != nil, after != nil, before != after { receiver = after }
                }
                return image
            }, foregroundPointer: { pid in
                XCTAssertEqual(pid, image.mapping.pid)
                return user
            }, post: { event, window, destination in
                XCTAssertEqual(event.type, .mouseMoved)
                XCTAssertEqual(window.id, image.mapping.id)
                XCTAssertEqual(destination, point)
                XCTAssertEqual(NativeInputActivity.stage, .preparation)
                receiver = destination
            })
            try position.move()
            try position.validate()
            XCTAssertEqual(receiver, point)
            XCTAssertEqual(user, after)
            XCTAssertEqual(checks, refresh ? 3 : 2)
            XCTAssertEqual(receipt.dispatch, "notDispatched")
            // Keep revalidating later downs without extra hovers.
            user = .zero
            try position.validate()
            XCTAssertEqual(checks, refresh ? 4 : 3)
            XCTAssertEqual(receipt.preparation.count, refresh ? 2 : 1)
        }
    }

    func testReceiverSamplingCannotOutliveTheLeaseOrReplayAPostedMove() throws {
        let target = try NativeTarget(["session": "s", "instance": "a", "rootWindow": "w",
                                       "surface": "doc", "node": NSNull(), "capture": "c"]).wire
        let intent = try NativeIntent(["kind": "key", "parameters": ["key": "Tab", "at": ["x": 1, "y": 2]]],
                                      mode: "write")
        let command = try NativeUnitCommand([
            "kind": "key_sequence", "target": target, "foreground": false, "primitiveId": "point"
        ])
        let execution = NativeExecution(state: .init(), session: "s", cancelActive: {}, cancelForSharingStop: {})
        let contract = NativePrimitiveContract(id: "point", node: nil, within: [], actuator: nil, receiver: nil,
                                                basis: [], unit: .windowPointKey)
        let resolved = ResolvedNativeTarget(contract: contract, binding: .init(wire: target, blocked: [], node: nil))
        let window = AXUIElementCreateApplication(812), other = AXUIElementCreateApplication(813)
        let original = NativeKeyboardRecipient.LocalFocus(element: window, window: window)
        let request = try NativeWindowPointKey(intent.parameters)
        let plan = NativeCapturedPointerPlan(mapping: mapping), point = try plan.point(request.pixel)
        let reasons = ["budget", "sheet", "focus", "geometry", "cancel", "translated", "menu"]
        for (reason, refresh) in reasons.flatMap({ [($0, false), ($0, true)] }) {
            let moves = refresh ? 2 : 1
            var now = 0.0
            let op = NativeOperation(timeoutMs: 50, writable: true, intent: intent, target: target,
                                     now: { now }, release: {}, cancelActive: {})
            defer { _ = op.finish() }
            let receipt = NativeExecutionReceipt(target: target, onEffect: {})
            let boundary = try NativeUnitBoundary.make(
                command, op: op, resolved: resolved, receipt: receipt, access: execution.controlAccess)
            var moved = 0
            let focus = NativeKeyboardRecipient.DispatchFocus()
            var samples = 0, trackingMenu = false
            let check = NativeWindowPointKey.recheck(focus, source: mapping, boundary: boundary, receiver: {
                samples += 1
                if reason == "focus", moved == moves { return .init(element: other, window: window) }
                if reason == "cancel", moved == moves { throw CancellationError() }
                return original
            }, capture: {
                if reason == "budget" { now = 1 }
                let frame = plan.mapping
                if reason == "translated" || reason == "geometry" && moved == moves {
                    return (.init(id: frame.id, pid: frame.pid, frame: frame.frame.offsetBy(dx: 1, dy: 0),
                                  title: nil, width: frame.width, height: frame.height), [])
                }
                if reason == "menu", moved == moves { trackingMenu = true }
                return (frame, reason == "sheet" && moved == moves ? ["newSheet"] : [])
            }, trackingMenu: { trackingMenu })
            do {
                let position = request.positioning(receipt: receipt, check: check, foregroundPointer: { _ in
                    CGPoint(x: refresh && moved > 0 ? 30 : 15, y: 45)
                }, post: { _, _, delivered in
                    if reason == "translated" { XCTAssertEqual(delivered.x, point.x + 1) }
                    moved += 1
                })
                try position.move()
                try position.validate()
                if reason != "translated" { XCTFail("the changed boundary authorized a key: " + reason) }
            } catch {
                if reason == "translated" { XCTFail("same window moved before hover: " + String(describing: error)) }
                if reason == "menu" { XCTAssertEqual((error as? DriverError)?.code, .inputUnavailable) }
                if reason == "sheet" { XCTAssertEqual((error as? DriverError)?.code, .blockedByModal) }
                BuildNativeFailureReceiptPass.run(error, kind: command.kind, foreground: false,
                                                  id: command.primitiveID, op: op, receipt: receipt)
            }
            XCTAssertEqual(moved, reason == "budget" ? 0 : moves, reason)
            XCTAssertEqual(samples, moved + 1)
            XCTAssertTrue(focus.expected.map { CFEqual($0.element, window) } == true)
            XCTAssertEqual(receipt.preparation.count, moved)
            XCTAssertEqual(receipt.dispatch, "notDispatched")
            XCTAssertNil(receipt.retryReason)
        }
    }
}
