// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

final class NativeScrollProgressTests: XCTestCase {
    private enum Stop: Error { case receiverChanged }

    func testQualifiedElementWheelDoesNotRequireProcessActivation() {
        XCTAssertTrue(NativePointerReadiness.ready(
            kind: .scroll, foreground: false, windowKind: .visualOnly, focus: .notRequired,
            backgroundPrepared: false, qualifiedDirectedScroll: true))
        XCTAssertFalse(NativePointerReadiness.ready(
            kind: .scroll, foreground: false, windowKind: .visualOnly, focus: .notRequired,
            backgroundPrepared: false))
        XCTAssertFalse(NativePointerReadiness.ready(
            kind: .scroll, foreground: false, windowKind: .identityConflict, focus: .notRequired,
            backgroundPrepared: false, qualifiedDirectedScroll: true))
        XCTAssertFalse(NativePointerReadiness.ready(
            kind: .scroll, foreground: false, windowKind: .visualOnly, focus: .notRequired,
            backgroundPrepared: false, requirement: .foregroundWindowPoint, qualifiedDirectedScroll: true))
        XCTAssertFalse(NativePointerReadiness.ready(
            kind: .click, foreground: false, windowKind: .keyRequiring, focus: .target,
            backgroundPrepared: false, qualifiedDirectedScroll: true))
    }

    @MainActor func testSelectedWheelRejectsChangedBasisBeforeColdPreparation() throws {
        let target = try NativeTarget(["session": "test", "instance": "app", "rootWindow": "window",
                                       "surface": "document", "node": "area", "capture": NSNull()]).wire
        let command = try NativeUnitCommand(["kind": "pointer_sequence", "primitiveId": "wheel",
                                             "target": target, "foreground": false])
        let intent = try NativeIntent(["kind": "scroll", "parameters": ["direction": "down", "pages": 1]], mode: "write")
        let op = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: target, release: {}, cancelActive: {})
        let actuator = try NativeInspectQuery.Actuator(["relation": "scrollPointer", "node": "member", "region": "area"])
        let contract = NativePrimitiveContract(id: "wheel", node: "area", within: [], actuator: actuator,
                                               receiver: nil, basis: [], unit: .pointer(.scroll))
        let execution = NativeExecution(state: NativeDesktopState(), session: "test", cancelActive: {}, cancelForSharingStop: {})
        let receipt = NativeExecutionReceipt(target: target, onEffect: { XCTFail("a stale wheel must produce no effect") })
        let boundary = NativeUnitBoundary(checkConditions: {}, checkSelection: { throw Stop.receiverChanged },
                                          markDispatchCheckingReceiver: { _ in XCTFail("unexpected input") },
                                          beforeDispatch: {}, checkHeldCapturedDrag: {})
        // Dispatch routes are selected before the write pipeline can prepare a cold background app.
        XCTAssertThrowsError(try NativeRoutePipeline.select(command, op: op,
            resolved: .init(contract: contract, binding: .init(wire: target, blocked: [], node: "area")), boundary: boundary,
            receipt: receipt, access: execution.controlAccess)) { XCTAssertTrue($0 is Stop, String(describing: $0)) }
        XCTAssertTrue(receipt.preparation.isEmpty)
        XCTAssertEqual(receipt.acceptedCount, 0)
    }

    @MainActor func testWheelResamplesTheSelectedPointOnlyOncePerEventAndAfterReceiverQueries() async throws {
        enum Change { case none, duringHover, duringReadiness }
        for change in [Change.none, .duringHover, .duringReadiness] {
            let wheel = try addressedScroll("down")
            let intent = try NativeIntent(["kind": "scroll", "parameters": ["direction": "down", "pages": 1]], mode: "write")
            let op = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:],
                                     release: {}, cancelActive: {})
            var scopeChecks = 0
            let scope: @MainActor () throws -> Void = { scopeChecks += 1 }
            let guardQuery = BuildNativePointerRoutePass.queryGuard(for: .scroll, operation: op, checkTarget: scope)
            var revision = 0, samples = [Int](), delivered = [CGEventType]()
            var blocked = false, stopped = false
            do {
                try await wheel.deliver(
                    check: { _, _ in
                        try ValidateNativePointerEventPass.run(
                            kind: .scroll, continuingDrag: false,
                            guardOperation: guardQuery,
                            checkTarget: {
                                try scope()
                                samples.append(revision)
                                if blocked { throw Stop.receiverChanged }
                            }, queryRecipient: { revision += 1 },
                            queryReadiness: {
                                if change == .duringReadiness, !delivered.isEmpty { blocked = true }
                                return true
                            }, checkPhysicalInput: {}, unavailable: { Stop.receiverChanged })
                    }, post: { event, _ in
                        delivered.append(event.type)
                        if change == .duringHover, event.type == .mouseMoved { blocked = true }
                    }, canRelease: { true }, skipped: { XCTFail() }, onDispatch: {}, onPosted: {},
                    willPostPointerPreparation: { _ in }, sleep: { _ in })
            } catch Stop.receiverChanged { stopped = true }
            XCTAssertEqual(scopeChecks, 2)
            XCTAssertEqual(samples, [1, 2], "\(change)")
            XCTAssertEqual(delivered, change == .none ? [.mouseMoved, .scrollWheel] : [.mouseMoved])
            XCTAssertEqual(stopped, change != .none)
        }
    }

    @MainActor func testCapturedWheelChecksAfterReadinessAndEachEntryHoverAndWheelQuery() async throws {
        for modal in [false, true] {
            let intent = try NativeIntent(["kind": "scroll", "parameters": [
                "x": 24, "y": 36, "direction": "down", "pages": 0.25,
            ]], mode: "write")
            let operation = NativeOperation(timeoutMs: 3000, writable: true, intent: intent,
                                            target: [:], release: {}, cancelActive: {})
            var reads = [Int](), generation = 0, blocked = false, stopped = false
            var posts = [CGEventType]()
            let scope: @MainActor () throws -> Void = {
                reads.append(generation)
                if blocked { throw Stop.receiverChanged }
            }
            let check = BuildNativePointerRoutePass.queryGuard(
                for: .scroll, operation: operation, checkTarget: scope)
            let wheel = try addressedScroll("down")
            try check()
            generation += 1
            try scope()
            do {
                try await wheel.deliver(
                    entry: trackingEntry(), check: { _, _ in
                        try ValidateNativePointerEventPass.run(
                            kind: .scroll, continuingDrag: false, guardOperation: check, checkTarget: scope,
                            queryRecipient: { generation += 1 }, queryReadiness: { true }, checkPhysicalInput: {},
                            unavailable: { Stop.receiverChanged })
                    }, post: { event, _ in
                        posts.append(event.type)
                        if modal, event.type == .mouseMoved { blocked = true }
                    }, canRelease: { true }, skipped: { XCTFail() }, onDispatch: {}, onPosted: {},
                    willPostPointerPreparation: { _ in }, sleep: { _ in })
            } catch Stop.receiverChanged { stopped = true }
            XCTAssertEqual(reads, [1, 2, 3, 4])
            XCTAssertEqual(posts.count, modal ? 2 : 3)
            XCTAssertEqual(posts.filter { $0 == .scrollWheel }.count, modal ? 0 : 1)
            XCTAssertEqual(stopped, modal)
        }
    }

    @MainActor func testQueryGuardStillChecksCancellationAndOtherGestures() async throws {
        let intent = try NativeIntent(["kind": "scroll", "parameters": ["direction": "down", "pages": 1]], mode: "write")
        let op = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:],
                                 release: {}, cancelActive: {})
        for kind in [NativePointerIntent.Kind.drag, .click] {
            let check = BuildNativePointerRoutePass.queryGuard(for: kind, operation: op) {
                throw Stop.receiverChanged
            }
            XCTAssertThrowsError(try check()) { XCTAssertTrue($0 is Stop) }
        }
        let check = BuildNativePointerRoutePass.queryGuard(for: .scroll, operation: op) {
            XCTFail("do not query a cancelled target")
        }
        let cancelled = Task { @MainActor in
            withUnsafeCurrentTask { $0?.cancel() }
            try check()
        }
        do {
            try await cancelled.value
            XCTFail("a cancelled operation must not begin receiver queries")
        } catch is CancellationError {}
    }

    @MainActor func testElementWheelRechecksSelectionAndCancellationAfterEachHover() async throws {
        let actuator = try NativeInspectQuery.Actuator(["relation": "scrollPointer", "node": "member", "region": "area"])
        let intent = try NativeIntent(["kind": "scroll", "parameters": ["direction": "down", "pages": 1]], mode: "write")
        for cancels in [false, true] {
            let operation = NativeOperation(timeoutMs: 3000, writable: true, intent: intent, target: [:],
                                            release: {}, cancelActive: {})
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var posted = [CGEventType]()
            var currentRegion = "area", cancelDuringSelection = false
            let boundary = NativeUnitBoundary(checkConditions: {}, checkSelection: {
                guard actuator.region == currentRegion else { throw Stop.receiverChanged }
                if cancelDuringSelection { withUnsafeCurrentTask { $0?.cancel() } }
            }, markDispatchCheckingReceiver: { try $0() }, beforeDispatch: {}, checkHeldCapturedDrag: {})
            let check = try BuildNativePointerRoutePass.targetCheck(
                for: .scroll, actuator: actuator, boundary: boundary, operation: operation)
            let wheel = try addressedScroll("down")
            let task = Task { @MainActor in
                for _ in 0..<2 {
                    try await wheel.deliver(check: { _, _ in try check() }, post: { event, _ in
                        posted.append(event.type)
                        if event.type == .mouseMoved, receipt.acceptedCount == 1 {
                            if cancels { cancelDuringSelection = true } else { currentRegion = "different-area" }
                        }
                    },
                        canRelease: { true }, skipped: { XCTFail("unexpected release") },
                        onDispatch: { operation.recordInputDispatch() }, onPosted: receipt.recordAccepted,
                        willPostPointerPreparation: receipt.recordNonRepeatablePreparation)
                }
            }
            do {
                try await task.value
                XCTFail("the second wheel must not be posted")
            } catch {
                XCTAssertTrue(cancels ? error is CancellationError : error is Stop, String(describing: error))
            }
            XCTAssertEqual(posted, [.mouseMoved, .scrollWheel, .mouseMoved])
            XCTAssertEqual(receipt.acceptedCount, 1)
        }
    }

    @MainActor func testCapturedWheelAndOtherGesturesUseTheirOwnTargetChecks() throws {
        let intent = try NativeIntent(["kind": "scroll", "parameters": ["direction": "down", "pages": 1]], mode: "write")
        let operation = NativeOperation(timeoutMs: 1000, writable: true, intent: intent, target: [:],
                                        release: {}, cancelActive: {})
        var checks = 0
        let boundary = NativeUnitBoundary(checkConditions: { checks += 1 },
            checkSelection: { XCTFail("this route has no selected wheel region") },
            markDispatchCheckingReceiver: { try $0() }, beforeDispatch: {}, checkHeldCapturedDrag: {})
        for kind in [NativePointerIntent.Kind.scroll, .click, .drag] {
            let check = try BuildNativePointerRoutePass.targetCheck(
                for: kind, actuator: nil, boundary: boundary, operation: operation)
            try check()
        }
        XCTAssertEqual(checks, 3)
    }

    @MainActor private func addressedScroll(_ direction: String) throws -> NativePointerEvents {
        let point = CGPoint(x: 24, y: 36)
        let intent = try NativePointerIntent(unit: "pointer_sequence", kind: "scroll", parameters: [
            "x": point.x, "y": point.y, "direction": direction, "pages": 0.25], foreground: false)
        return try NativePointerEvents(request: intent, from: point, to: nil,
            viewport: CGSize(width: 100, height: 80), source: Input.source(), windowID: 827, positionBeforeGesture: true)
    }

    @MainActor private func trackingEntry() throws -> CGEvent {
        try XCTUnwrap(NSEvent.enterExitEvent(
            with: .mouseEntered, location: CGPoint(x: 24, y: 36), modifierFlags: [], timestamp: 0,
            windowNumber: 827, context: nil, eventNumber: 0, trackingNumber: 0, userData: nil)?.cgEvent)
    }

    func testClippedChromiumWheelOpeningPreservesOrdinaryCandidates() {
        let inner = CGRect(x: 201, y: 228, width: 207, height: 126)
        let ordinary = NativeAnchoredWheelHit.candidates(in: inner)
        XCTAssertEqual(ordinary.map(\.point), [
            CGPoint(x: 304.5, y: 291), CGPoint(x: 226.875, y: 291), CGPoint(x: 382.125, y: 291),
            CGPoint(x: 304.5, y: 243.75), CGPoint(x: 304.5, y: 338.25),
        ])
        XCTAssertEqual(ordinary.map(\.source), [.center, .edge, .edge, .edge, .edge])
        let content = CGRect(x: 158, y: 176, width: 247, height: 224)
        let blocker = CGRect(x: 191, y: 220, width: 207, height: 133)
        let expected = NativeAnchoredWheelHit.Candidate(point: CGPoint(x: 401.5, y: 291), source: .exposedStrip)
        XCTAssertEqual(NativeAnchoredWheelHit.clippedOpening(in: inner, content: content, blocker: blocker), expected)

        let unclippedContent = CGRect(x: 158, y: 176, width: 262, height: 224)
        XCTAssertNil(NativeAnchoredWheelHit.clippedOpening(in: inner, content: unclippedContent, blocker: blocker))
        XCTAssertNil(NativeAnchoredWheelHit.clippedOpening(in: inner, content: content, blocker: inner))
        let middleBlocker = CGRect(x: 250, y: 220, width: 70, height: 133)
        XCTAssertNil(NativeAnchoredWheelHit.clippedOpening(in: inner, content: content, blocker: middleBlocker))
        let blockerAtClippedEdge = CGRect(x: 250, y: 220, width: 165, height: 133)
        XCTAssertNil(NativeAnchoredWheelHit.clippedOpening(in: inner, content: content, blocker: blockerAtClippedEdge))
    }

    @MainActor func testNestedWheelTargetsTheExposedStripWithoutShrinkingItsPageDistance() throws {
        let window = WindowGeometry.WindowMapping(id: 827, pid: 24,
            frame: CGRect(x: 0, y: 0, width: 300, height: 300), title: nil, width: 600, height: 600)
        let inner = CGRect(x: 30, y: 95, width: 120, height: 140)
        let outer = CGRect(x: 12, y: 35, width: 180, height: 95)
        let viewport = NativeElementViewport(frame: inner, clipped: inner.intersection(outer), exposure: nil,
            verticalClip: nil, mapping: window, requiresExactElementHit: false)
        let wheel = viewport.wheel
        XCTAssertFalse(outer.contains(CGPoint(x: inner.midX, y: inner.midY)))
        let candidates = NativeElementHitSelection.candidates(bounds: wheel.hitBounds, activationPoint: nil, expand: false)
        let point = try XCTUnwrap(candidates.first).point
        XCTAssertTrue(outer.contains(point))
        XCTAssertEqual(point, CGPoint(x: 90, y: 112.5))

        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "scroll", parameters: [
            "direction": "down", "pages": 0.25], foreground: false, element: true)
        let sequence = try NativePointerEvents(request: request, from: point, to: nil,
            viewport: wheel.pageSize, source: Input.source(), windowID: window.id, positionBeforeGesture: true)
        let event = try XCTUnwrap(sequence.items.compactMap(\.event).first(where: { $0.type == .scrollWheel }))
        XCTAssertEqual(event.getIntegerValueField(.scrollWheelEventPointDeltaAxis1), -35)
    }

    @MainActor func testFullyClippedNestedViewportHasNoWheelHitCandidate() {
        let window = WindowGeometry.WindowMapping(id: 827, pid: 24,
            frame: CGRect(x: 0, y: 0, width: 300, height: 300), title: nil, width: 600, height: 600)
        let inner = CGRect(x: 30, y: 140, width: 120, height: 140)
        let outer = CGRect(x: 12, y: 35, width: 180, height: 95)
        let viewport = NativeElementViewport(frame: inner, clipped: inner.intersection(outer), exposure: nil,
            verticalClip: nil, mapping: window, requiresExactElementHit: false)
        XCTAssertTrue(NativeElementHitSelection.candidates(
            bounds: viewport.wheel.hitBounds, activationPoint: nil, expand: false).isEmpty)
    }

    @MainActor func testElementWheelUsesTheSameReceiverLivePageSizeAfterHover() async throws {
        let window = WindowGeometry.WindowMapping(id: 827, pid: 24,
            frame: CGRect(x: 0, y: 0, width: 360, height: 360), title: nil, width: 720, height: 720)
        let region = CGRect(x: 30, y: 95, width: 120, height: 140)
        let candidate = try XCTUnwrap(NativeElementHitSelection.candidates(
            bounds: region, activationPoint: nil, expand: false).first)
        func geometry(_ frame: CGRect) -> NativeElementPointerUnit.Geometry {
            let viewport = NativeElementViewport(frame: frame, clipped: frame, exposure: nil,
                verticalClip: nil, mapping: window, requiresExactElementHit: false)
            let wheel = viewport.wheel
            return NativeElementPointerUnit.Geometry(
                mapping: window, frame: frame, visible: wheel.hitBounds, candidate: candidate,
                wheelPageSize: wheel.pageSize)
        }
        let initial = geometry(region)
        let afterHover = geometry(CGRect(x: 30, y: 95, width: 200, height: 220))
        XCTAssertFalse(afterHover.permitsFrozenDispatch(from: initial, basis: .exactHit,
            preservesFrame: true, kind: .scroll, exactOriginalHit: true))
        XCTAssertFalse(afterHover.permitsFrozenDispatch(from: initial, basis: .exactHit,
            preservesFrame: false, kind: .scroll, exactOriginalHit: false))
        XCTAssertFalse(afterHover.permitsFrozenDispatch(from: initial, basis: .ownedControlPart,
            preservesFrame: false, kind: .scroll, exactOriginalHit: false))
        let movedAway = geometry(CGRect(x: 160, y: 95, width: 200, height: 220))
        XCTAssertFalse(movedAway.permitsFrozenDispatch(from: initial, basis: .exactHit,
            preservesFrame: false, kind: .scroll, exactOriginalHit: true))
        for (direction, vertical, horizontal): (String, Int64, Int64) in [("down", -55, 0), ("right", 0, -50)] {
            let request = try NativePointerIntent(unit: "pointer_sequence", kind: "scroll", parameters: [
                "direction": direction, "pages": 0.25], foreground: false, element: true)
            let sequence = try NativePointerEvents(
                request: request, from: initial.point, to: nil, viewport: try XCTUnwrap(initial.wheelPageSize),
                source: Input.source(), windowID: window.id, positionBeforeGesture: true)
            var observed = initial
            var requested = [CGEvent]()
            var dispatched = 0
            var accepted = 0
            try await sequence.deliver(check: { point, _ in
                XCTAssertEqual(point, initial.point)
                guard observed.permitsFrozenDispatch(from: initial, basis: .exactHit,
                    preservesFrame: false, kind: .scroll, exactOriginalHit: true)
                else { throw Stop.receiverChanged }
            }, post: { event, point in
                XCTAssertEqual(point, initial.point)
                if event.type == .mouseMoved { observed = afterHover }
                if event.type == .scrollWheel { requested.append(event) }
            }, canRelease: { true }, skipped: { XCTFail("scroll does not own a release") },
                onDispatch: { dispatched += 1 }, onPosted: { accepted += 1 },
                liveWheelGeometry: { (direction, 0.25, observed.wheelPageSize!) })
            XCTAssertEqual(requested.count, 1, direction)
            XCTAssertEqual(dispatched, 1, direction)
            XCTAssertEqual(accepted, 1, direction)
            let event = try XCTUnwrap(requested.first)
            XCTAssertEqual(event.getIntegerValueField(.scrollWheelEventPointDeltaAxis1), vertical, direction)
            XCTAssertEqual(event.getIntegerValueField(.scrollWheelEventPointDeltaAxis2), horizontal, direction)
        }
    }

    @MainActor func testLocalElementWheelSurvivesSameOriginWindowResizeAfterHover() async throws {
        let pid = ProcessInfo.processInfo.processIdentifier
        let element = AXUIElementCreateApplication(pid)
        let unit = NativeElementPointerUnit(application: .current, window: element, element: element, kind: .scroll)
        let point = CGPoint(x: 130, y: 145)
        func geometry(windowX: CGFloat = 30, height: CGFloat) -> NativeElementPointerUnit.Geometry {
            let frame = CGRect(x: windowX, y: 40, width: 400, height: height)
            return .init(mapping: .init(id: 827, pid: pid, frame: frame, title: nil, width: 800, height: Int(height * 2)),
                         frame: frame, visible: frame, candidate: .init(point: point, source: .center),
                         wheelPageSize: frame.size)
        }
        let initial = geometry(height: 360)
        let resized = geometry(height: 400)
        let translated = geometry(windowX: 31, height: 400)
        XCTAssertFalse(unit.permitsFrozenDispatch(translated, from: initial, basis: .exactHit, hit: element))
        XCTAssertFalse(unit.permitsFrozenDispatch(resized, from: initial, basis: .exactHit, hit: nil))
        var locked = unit
        locked.frozenGeometry = initial
        XCTAssertFalse(locked.permitsFrozenDispatch(resized, from: initial, basis: .exactHit, hit: element))
        var remote = unit
        let otherProcess = AXUIElementCreateApplication(getppid())
        remote.member = otherProcess
        XCTAssertFalse(remote.permitsFrozenDispatch(resized, from: initial, basis: .exactHit, hit: otherProcess))

        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "scroll", parameters: [
            "direction": "down", "pages": 0.25], foreground: false, element: true)
        let sequence = try NativePointerEvents(
            request: request, from: point, to: nil, viewport: try XCTUnwrap(initial.wheelPageSize),
            source: Input.source(), windowID: initial.mapping.id, positionBeforeGesture: true)
        var observed = initial
        var wheels = [CGEvent]()
        var dispatches = 0
        try await sequence.deliver(check: { currentPoint, _ in
            XCTAssertEqual(currentPoint, point)
            guard unit.permitsFrozenDispatch(observed, from: initial, basis: .exactHit, hit: element) else {
                throw Stop.receiverChanged
            }
        }, post: { event, currentPoint in
            if event.type == .mouseMoved { observed = resized }
            if event.type == .scrollWheel {
                BackgroundEvents.addressPointerEvent(event, window: initial.mapping, point: currentPoint)
                wheels.append(event)
            }
        }, canRelease: { true }, skipped: { XCTFail("scroll does not own a release") },
            onDispatch: { dispatches += 1 }, onPosted: {},
            liveWheelGeometry: { ("down", 0.25, try XCTUnwrap(observed.wheelPageSize)) })
        XCTAssertEqual(dispatches, 1)
        let wheel = try XCTUnwrap(wheels.first)
        XCTAssertEqual(wheels.count, 1)
        XCTAssertEqual(wheel.location, point)
        XCTAssertEqual(wheel.getIntegerValueField(CGEventField(rawValue: 51)!), Int64(initial.mapping.id))
        XCTAssertEqual(wheel.getIntegerValueField(.scrollWheelEventPointDeltaAxis1), -100)
    }

    @MainActor func testAnchoredElementWheelAcceptsItsResizedViewportAtTheOriginalPoint() async throws {
        let mapping = WindowGeometry.WindowMapping(id: 827, pid: 24,
            frame: CGRect(x: 0, y: 0, width: 360, height: 360), title: nil, width: 720, height: 720)
        let region = AXUIElementCreateApplication(24)
        let member = AXUIElementCreateApplication(25)
        let unit = NativeElementPointerUnit(
            application: .current, window: region, element: region, member: member, kind: .scroll,
            scrollAnchorRequired: true)
        let clip = CGRect(x: 40, y: 100, width: 150, height: 95)
        let point = CGPoint(x: 100, y: 145)
        let candidate = NativeElementHitSelection.Candidate(point: point, source: .memberCenter)
        func geometry(_ frame: CGRect) -> NativeElementPointerUnit.Geometry {
            .init(mapping: mapping, frame: frame, visible: frame.intersection(clip), candidate: candidate,
                  wheelPageSize: frame.size)
        }
        let initial = geometry(CGRect(x: 30, y: 95, width: 120, height: 140))
        let resized = geometry(CGRect(x: 30, y: 95, width: 200, height: 220))
        XCTAssertNotEqual(resized.visible, resized.frame)
        XCTAssertFalse(unit.permitsFrozenDispatch(resized, from: initial, basis: .exactHit, hit: region))
        XCTAssertFalse(unit.permitsFrozenDispatch(
            geometry(CGRect(x: 160, y: 95, width: 200, height: 220)), from: initial, basis: .exactHit, hit: member))
        var locked = unit
        locked.frozenGeometry = initial
        XCTAssertFalse(locked.permitsFrozenDispatch(resized, from: initial, basis: .exactHit, hit: member))

        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "scroll", parameters: [
            "direction": "down", "pages": 0.25], foreground: false, element: true)
        let sequence = try NativePointerEvents(
            request: request, from: point, to: nil, viewport: try XCTUnwrap(initial.wheelPageSize),
            source: Input.source(), windowID: mapping.id, positionBeforeGesture: true)
        var observed = initial
        var wheels = [CGEvent]()
        var dispatches = 0
        try await sequence.deliver(check: { currentPoint, _ in
            XCTAssertEqual(currentPoint, point)
            guard unit.permitsFrozenDispatch(observed, from: initial, basis: .exactHit, hit: member) else {
                throw Stop.receiverChanged
            }
        }, post: { event, currentPoint in
            XCTAssertEqual(currentPoint, point)
            if event.type == .mouseMoved { observed = resized }
            if event.type == .scrollWheel {
                BackgroundEvents.addressPointerEvent(event, window: observed.mapping, point: currentPoint)
                wheels.append(event)
            }
        }, canRelease: { true }, skipped: { XCTFail("scroll does not own a release") },
            onDispatch: { dispatches += 1 }, onPosted: {},
            liveWheelGeometry: { ("down", 0.25, try XCTUnwrap(observed.wheelPageSize)) })
        XCTAssertEqual(wheels.count, 1)
        XCTAssertEqual(dispatches, 1)
        let wheel = try XCTUnwrap(wheels.first)
        XCTAssertEqual(wheel.getIntegerValueField(CGEventField(rawValue: 51)!), Int64(mapping.id))
        XCTAssertEqual(wheel.getIntegerValueField(.eventTargetUnixProcessID), Int64(mapping.pid))
        XCTAssertEqual(wheel.getIntegerValueField(.scrollWheelEventPointDeltaAxis1), -55)
        XCTAssertEqual(wheel.getIntegerValueField(.scrollWheelEventPointDeltaAxis2), 0)
    }

    func testClickExposureAcceptsProgressWhenTheNextWheelNeedsAnotherAxis() {
        let viewport = CGRect(x: 0, y: 0, width: 100, height: 100)
        for (initial, afterWheel, direction, nextDirection): (CGRect, CGRect, String, String) in [
            (.init(x: 160, y: 210, width: 20, height: 20),
             .init(x: 160, y: 40, width: 20, height: 20), "down", "right"),
            (.init(x: -140, y: -90, width: 20, height: 20),
             .init(x: 40, y: -90, width: 20, height: 20), "left", "up")
        ] {
            XCTAssertEqual(NativeElementViewport.movement(frame: initial, viewport: viewport)?.direction, direction)
            XCTAssertEqual(NativeElementViewport.movement(frame: afterWheel, viewport: viewport)?.direction, nextDirection)
            let clipped = afterWheel.intersection(viewport)
            XCTAssertTrue(clipped.isEmpty)
            XCTAssertTrue(NativeElementViewport.progressed(
                frame: afterWheel, clipped: clipped, window: viewport, from: initial, originalWindow: viewport,
                viewport: viewport, direction: direction), direction)
        }
    }

    func testClickExposureRequiresMotionTowardTheViewportOnTheRequestedAxis() {
        let viewport = CGRect(x: 0, y: 0, width: 100, height: 100)
        let initial = CGRect(x: 160, y: 210, width: 20, height: 20)
        XCTAssertEqual(NativeElementViewport.movement(frame: initial, viewport: viewport)?.direction, "down")
        for (frame, expected): (CGRect, Bool) in [
            (initial, false),
            (initial.offsetBy(dx: -60, dy: 0), false),
            (initial.offsetBy(dx: 0, dy: 20), false),
            (initial.offsetBy(dx: 0, dy: -250), false),
            (initial.offsetBy(dx: 0, dy: -0.25), false),
            (initial.offsetBy(dx: 0, dy: -20), true),
            (initial.offsetBy(dx: -120, dy: -170), true)
        ] {
            XCTAssertEqual(NativeElementViewport.progressed(
                frame: frame, clipped: frame.intersection(viewport), window: viewport,
                from: initial, originalWindow: viewport, viewport: viewport, direction: "down"), expected, "\(frame)")
        }
        let translatedWindow = viewport.offsetBy(dx: 200, dy: -100)
        let translatedFrame = initial.offsetBy(dx: 200, dy: -100)
        XCTAssertFalse(NativeElementViewport.progressed(
            frame: translatedFrame, clipped: translatedFrame.intersection(translatedWindow), window: translatedWindow,
            from: initial, originalWindow: viewport, viewport: viewport, direction: "down"))
    }

    @MainActor func testClickExposureRechecksItsOriginalWheelReceiverAfterTracking() async throws {
        let window = WindowGeometry.WindowMapping(id: 827, pid: 24,
            frame: CGRect(x: 0, y: 0, width: 300, height: 300), title: nil, width: 300, height: 300)
        let region = AXUIElementCreateApplication(5024)
        let sibling = AXUIElementCreateApplication(5025)
        let originalViewport = CGRect(x: 20, y: 20, width: 100, height: 80)
        let target = CGRect(x: 35, y: 195, width: 20, height: 22)
        let original = NativeElementViewport.Exposure(mapping: window, region: region, viewport: originalViewport,
            frame: target, direction: "down", pages: 1, distance: 80)
        let resized = NativeElementViewport.Exposure(mapping: window, region: region,
            viewport: CGRect(x: 20, y: 20, width: 100, height: 120),
            frame: target, direction: "down", pages: 1, distance: 120)
        let closer = NativeElementViewport.Exposure(mapping: window, region: region, viewport: originalViewport,
            frame: target.offsetBy(dx: 0, dy: -40), direction: "down", pages: 0.5, distance: 40)
        let rightFrame = CGRect(x: 175, y: 45, width: 20, height: 22)
        let rightward = try XCTUnwrap(NativeElementViewport.movement(frame: rightFrame, viewport: originalViewport))
        XCTAssertEqual(rightward.direction, "right")
        let reflowed = NativeElementViewport.Exposure(mapping: window, region: region, viewport: originalViewport,
            frame: rightFrame, direction: rightward.direction, pages: rightward.pages, distance: rightward.distance)
        let moved = NativeElementViewport.Exposure(mapping: window, region: region,
            viewport: originalViewport.offsetBy(dx: 140, dy: 0), frame: target, direction: "down", pages: 1, distance: 80)
        let replaced = NativeElementViewport.Exposure(mapping: window, region: sibling, viewport: originalViewport,
            frame: target, direction: "down", pages: 1, distance: 80)
        let request = try NativePointerIntent(unit: "pointer_sequence", kind: "scroll", parameters: [
            "direction": "down", "pages": 1], foreground: false, element: true)

        for (name, exposure, visible, wheelExpected, fails) in [
            ("same", original, false, true, false),
            ("resized", resized, false, true, false),
            ("closer", closer, false, true, false),
            ("reflowed to the other axis", reflowed, false, true, false),
            ("moved away", moved, false, false, true),
            ("replaced", replaced, false, false, true),
            ("already visible", nil, true, false, false)
        ] {
            let sequence = try NativePointerEvents(request: request, from: original.point, to: nil,
                viewport: originalViewport.size, source: Input.source(), windowID: window.id)
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            let evidence = NativeClickEvidence(target: [:])
            var posted = [CGEventType](), sampled = false
            var wheels = [CGEvent]()
            do {
                let basis = try await ScrollNativeClickTargetPass.dispatchWheel(original, sampleViewport: {
                    XCTAssertEqual(posted, [.mouseMoved], name)
                    sampled = true
                    return NativeElementViewport(frame: exposure?.frame ?? target, clipped: visible ? target : .null,
                        exposure: exposure,
                        verticalClip: nil, mapping: window, requiresExactElementHit: false)
                }, receipt: receipt, evidence: evidence) { geometry, beforeWheel, tracking in
                    try await sequence.deliver(check: { _, _ in }, post: { event, point in
                        XCTAssertEqual(point, original.point, name)
                        posted.append(event.type)
                        if event.type == .scrollWheel { wheels.append(event) }
                    },
                        canRelease: { true }, skipped: { XCTFail("wheel has no release") }, onDispatch: beforeWheel,
                        onPosted: {}, willPostPointerPreparation: tracking, liveWheelGeometry: geometry)
                }
                XCTAssertFalse(fails, name)
                XCTAssertEqual(basis?.viewport, wheelExpected ? exposure?.viewport : nil, name)
            } catch let error as DriverError {
                XCTAssertTrue(fails, name)
                XCTAssertEqual(error.code, .inputUnavailable, name)
            }
            XCTAssertTrue(sampled, name)
            XCTAssertEqual(posted, wheelExpected ? [.mouseMoved, .scrollWheel] : [.mouseMoved], name)
            XCTAssertEqual(wheels.count, wheelExpected ? 1 : 0, name)
            if wheelExpected, let exposure, let wheel = wheels.first {
                let distance = -Int64(exposure.distance)
                let vertical = exposure.direction == "down"
                XCTAssertEqual(wheel.getIntegerValueField(.scrollWheelEventPointDeltaAxis1), vertical ? distance : 0, name)
                XCTAssertEqual(wheel.getIntegerValueField(.scrollWheelEventPointDeltaAxis2), vertical ? 0 : distance, name)
            }
            XCTAssertTrue(receipt.preparation.contains("window-directed hover"), name)
            XCTAssertEqual(receipt.dispatch, "notDispatched", name)  // preparation is not the requested click
            XCTAssertFalse(evidence.permitsReselection, name)
            if wheelExpected {
                evidence.confirmViewportProgress(window: window.id)
                XCTAssertTrue(evidence.permitsReselection, name)
            }
        }
    }

    @MainActor func testReceiverLossAfterPositioningDoesNotReportAWheelDispatch() async throws {
        let scroll = try addressedScroll("down")
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        var posted = [CGEventType](), stages = [NativeInputActivity.Stage]()
        do {
            try await scroll.deliver(check: { _, _ in if !posted.isEmpty { throw Stop.receiverChanged } },
                post: { event, _ in posted.append(event.type); stages.append(NativeInputActivity.stage) },
                canRelease: { true }, skipped: { XCTFail("scroll does not own a button release") },
                onDispatch: { receipt.dispatch = "unknown" }, onPosted: receipt.recordAccepted,
                willPostPointerPreparation: receipt.recordNonRepeatablePreparation,
                liveWheelGeometry: {
                    XCTFail("an unverified wheel receiver must never supply the page size")
                    return ("down", 0.25, .zero)
                })
            XCTFail("the receiver change should stop the first wheel")
        } catch Stop.receiverChanged { receipt.recordFailure(Stop.receiverChanged) }
        XCTAssertEqual(posted, [.mouseMoved])
        XCTAssertEqual(stages, [.preparation])
        XCTAssertEqual(receipt.preparation, ["window-directed hover"])
        XCTAssertTrue(receipt.nonRepeatablePreparation)
        XCTAssertEqual(receipt.acceptedCount, 0)
        XCTAssertEqual(receipt.dispatch, "notDispatched")
    }

    @MainActor func testTrackingEntryCanChangeTargetWithoutDispatchingAScroll() async throws {
        let scroll = try addressedScroll("down")
        let entry = try trackingEntry()
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        var posted = [CGEventType](), stages = [NativeInputActivity.Stage]()
        do {
            try await scroll.deliver(entry: entry, check: { _, _ in if !posted.isEmpty { throw Stop.receiverChanged } },
                post: { event, _ in posted.append(event.type); stages.append(NativeInputActivity.stage) },
                canRelease: { true }, skipped: { XCTFail("scroll does not own a button release") },
                onDispatch: { receipt.dispatch = "unknown" }, onPosted: receipt.recordAccepted,
                willPostPointerPreparation: receipt.recordNonRepeatablePreparation)
            XCTFail("tracking entry changed the receiver before positioning or wheel dispatch")
        } catch Stop.receiverChanged { receipt.recordFailure(Stop.receiverChanged) }
        XCTAssertEqual(posted, [entry.type])
        XCTAssertEqual(stages, [.preparation])
        XCTAssertEqual(receipt.preparation, ["window-directed tracking entry"])
        XCTAssertTrue(receipt.nonRepeatablePreparation)
        XCTAssertEqual(receipt.acceptedCount, 0)
        XCTAssertEqual(receipt.dispatch, "notDispatched")
    }

    @MainActor func testCompletedScrollPostsExactlyOneWheelOnTheRequestedAxis() async throws {
        for (direction, vertical, horizontal): (String, Int64, Int64) in [
            ("down", -20, 0), ("up", 20, 0), ("right", 0, -25), ("left", 0, 25)
        ] {
            let scroll = try addressedScroll(direction)
            let entry = direction == "up" ? try trackingEntry() : nil
            let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
            var types = [CGEventType](), stages = [NativeInputActivity.Stage]()
            try await scroll.deliver(entry: entry, check: { _, _ in }, post: { event, point in
                XCTAssertEqual(point, CGPoint(x: 24, y: 36))
                types.append(event.type)
                stages.append(NativeInputActivity.stage)
                if event.type == .scrollWheel {
                    XCTAssertEqual(event.getIntegerValueField(.scrollWheelEventPointDeltaAxis1), vertical, direction)
                    XCTAssertEqual(event.getIntegerValueField(.scrollWheelEventPointDeltaAxis2), horizontal, direction)
                }
            }, canRelease: { true }, skipped: { XCTFail("scroll does not own a button release") },
                onDispatch: { receipt.dispatch = "unknown" }, onPosted: receipt.recordAccepted,
                willPostPointerPreparation: receipt.recordNonRepeatablePreparation)
            let tracking = entry.map { [$0.type] } ?? []
            XCTAssertEqual(types, tracking + [.mouseMoved, .scrollWheel], direction)
            XCTAssertEqual(stages, Array(repeating: .preparation, count: tracking.count + 1) + [.input], direction)
            let preparation = entry != nil ? ["window-directed tracking entry"] : []
            XCTAssertEqual(receipt.preparation, preparation + ["window-directed hover"], direction)
            XCTAssertEqual(receipt.acceptedCount, 1, direction)
        }
    }
}
