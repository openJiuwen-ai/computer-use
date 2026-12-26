// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import os
import XCTest
@testable import ComputerUseDriver

@MainActor
final class CapturedWindowDocumentTests: XCTestCase {
    /// Only AXDocument and the WindowServer row are faked. The published
    /// capture and the input scope/mapping use the same real WindowCapture.
    @MainActor private final class Fixture {
        let target = AXUIElementCreateApplication(7821)
        let mapping = WindowGeometry.WindowMapping(
            id: 92, pid: 7821, frame: CGRect(x: 18, y: 72, width: 200, height: 80),
            title: nil, width: 400, height: 160)
        lazy var row: [String: Any]? = [
            kCGWindowNumber as String: NSNumber(value: mapping.id),
            kCGWindowOwnerPID as String: NSNumber(value: mapping.pid),
            kCGWindowBounds as String: mapping.frame.dictionaryRepresentation,
            kCGWindowIsOnscreen as String: true,
        ]
        var result: AXRead<String> = .value("file:///A")
        var next: AXRead<String>?
        var reads = 0
        var windowReads = 0
        var onWindowRead: ((Int) -> Void)?
        var cancelOnRead = false
        lazy var identity = CapturedWindowIdentity(readDocument: { [unowned self] window, _ in
            XCTAssertTrue(CFEqual(window, self.target))
            self.reads += 1
            if self.cancelOnRead { withUnsafeCurrentTask { $0?.cancel() } }
            if let next = self.next {
                self.next = nil
                return next
            }
            return self.result
        }, windowInfo: { [unowned self] id in
            XCTAssertEqual(id, self.mapping.id)
            self.windowReads += 1
            self.onWindowRead?(self.windowReads)
            return self.row
        })
        lazy var screen = WindowCapture(observation: identity)
    }

    func testFinalGeometryUsesExactOnscreenOwnerCheckOnlyWithinTheSameValidation() async throws {
        let fixture = Fixture()
        let mapping = fixture.mapping
        var current = try XCTUnwrap(fixture.row)
        try fixture.identity.validateCaptureGeometry(mapping, current: current)
        XCTAssertEqual(fixture.windowReads, 0)
        current[kCGWindowBounds as String] = mapping.frame.offsetBy(dx: 9, dy: 0).dictionaryRepresentation
        XCTAssertThrowsError(try fixture.identity.validateCaptureGeometry(mapping, current: current)) {
            XCTAssertTrue($0 is WindowCapturePending)
        }
        current[kCGWindowOwnerPID as String] = mapping.pid + 1
        XCTAssertThrowsError(try fixture.identity.validateCaptureGeometry(mapping, current: current)) {
            XCTAssertTrue($0 is ObservationChanged)
        }
        current[kCGWindowNumber as String] = mapping.id + 1
        try fixture.identity.validateCaptureGeometry(mapping, current: current)
        current[kCGWindowNumber as String] = mapping.id
        current[kCGWindowIsOnscreen as String] = false
        try fixture.identity.validateCaptureGeometry(mapping, current: current)
        try fixture.identity.validateCaptureGeometry(mapping)
        XCTAssertEqual(fixture.windowReads, 3)
    }

    func testCapturedClickUsesOperationGuardBetweenTranslationAndReadiness() async throws {
        enum Stop: Error { case cancelled }
        let cases: [(String, [String: Any])] = [
            ("click", ["x": 24, "y": 36, "button": "left", "count": 1]),
            ("scroll", ["x": 24, "y": 36, "direction": "down", "pages": 0.25]),
            ("drag", ["fromX": 24, "fromY": 36, "toX": 96, "toY": 36]),
        ]
        for (kind, parameters) in cases {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target)
            let entry = NativeCapture.Entry(
                binding: ["capture": "original"], surface: .init(
                    owner: .current, window: "window", scope: "scope", parent: nil, element: fixture.target, native: nil),
                screen: fixture.screen, mapping: fixture.mapping, windowAttributes: [:])
            let unit = NativePointerUnit(capture: .init(entry: entry, mapping: fixture.mapping, blocked: []))
            let intent = try NativePointerIntent(
                unit: "pointer_sequence", kind: kind, parameters: parameters, foreground: false)
            var stages = [String]()
            fixture.onWindowRead = { _ in stages.append("translation") }
            do {
                try await unit.deliver(intent, check: {
                    stages.append("scope")
                    if fixture.windowReads > 0 { throw Stop.cancelled }
                }, guardOperation: {
                    stages.append("guard")
                    throw Stop.cancelled
                }, onDispatch: { XCTFail() }, onPosted: { XCTFail() }, onCleanupUnknown: { XCTFail() })
                XCTFail("a cancelled query must not post")
            } catch Stop.cancelled {}
            XCTAssertEqual(stages, ["scope", "translation", kind == "drag" ? "scope" : "guard"], kind)
        }
    }

    func testElementPointChecksCancellationAfterSelectionWithOrWithoutAPositionRefresh() async throws {
        enum Stop: Error { case cancelled }
        let fixture = Fixture()
        let unit = NativePointerUnit(application: .current, window: fixture.mapping)
        let click = try NativePointerIntent(
            unit: "pointer_sequence", kind: "click", parameters: [:], foreground: false, element: true)
        let refresh: () throws -> NativeElementPointerUnit.Geometry = {
            XCTFail()
            throw Stop.cancelled
        }
        for point in [NativePointerUnit.ElementPoint(refresh: refresh), .init(refresh: nil)] {
            var stages = [String]()
            do {
                try await unit.deliver(
                    click, from: .zero, to: nil, viewport: fixture.mapping.frame.size,
                    check: {
                        stages.append("scope")
                        throw Stop.cancelled
                    },
                    guardOperation: {
                        stages.append("guard")
                        throw Stop.cancelled
                    }, onDispatch: { XCTFail() }, onPosted: { XCTFail() }, onCleanupUnknown: { XCTFail() },
                    elementPoint: point)
                XCTFail("a cancelled query must not post")
            } catch Stop.cancelled {}
            XCTAssertEqual(stages, ["guard"])
        }
    }

    func testSuppliedGeometryAloneDoesNotProveTheOriginalScopeWasChecked() async throws {
        enum Stop: Error { case cancelled }
        let fixture = Fixture()
        let unit = NativePointerUnit(application: .current, window: fixture.mapping)
        let click = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: ["x": 24, "y": 36],
                                            foreground: false)
        var stages = [String]()
        do {
            try await unit.deliver(
                click, from: .zero, to: nil, viewport: fixture.mapping.frame.size,
                check: { stages.append("scope"); throw Stop.cancelled },
                guardOperation: { stages.append("guard"); throw Stop.cancelled },
                captureGeometry: { _, _ in XCTFail(); throw Stop.cancelled },
                onDispatch: { XCTFail() }, onPosted: { XCTFail() }, onCleanupUnknown: { XCTFail() })
            XCTFail("a cancelled query must not post")
        } catch Stop.cancelled {}
        XCTAssertEqual(stages, ["scope"])
    }

    func testCaptureScopeOnlySpansTranslationAndReadyAddressedClickQuery() throws {
        enum Mode: CaseIterable {
            case single, right, double, wheel, prepared, unavailable, content, blocked, cancelled, replaced
        }
        enum Stop: Error { case blocked }
        for mode in Mode.allCases {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target)
            let entry = NativeCapture.Entry(
                binding: ["capture": "original"], surface: .init(
                    owner: .current, window: "window", scope: "scope", parent: nil, element: fixture.target, native: nil),
                screen: fixture.screen, mapping: fixture.mapping, windowAttributes: [:])
            let unit = NativePointerUnit(capture: .init(entry: entry, mapping: fixture.mapping, blocked: []),
                                         pointerRequirement: mode == .content ? .contentReceiver : .addressedWindow)
            let parameters: [String: Any] = mode == .wheel
                ? ["x": 24, "y": 36, "direction": "down", "pages": 0.25]
                : ["x": 24, "y": 36, "button": mode == .right ? "right" : "left", "count": mode == .double ? 2 : 1]
            let request = try NativePointerIntent(
                unit: "pointer_sequence", kind: mode == .wheel ? "scroll" : "click",
                parameters: parameters, foreground: false)
            var stages = [String]()
            fixture.onWindowRead = { _ in stages.append("translation") }
            let scope: @MainActor () throws -> Void = {
                stages.append("scope")
                if mode == .blocked || mode == .replaced && fixture.windowReads > 0 { throw Stop.blocked }
            }
            do {
                let capture = try unit.checkedCapture(
                    request, preparedClick: mode == .prepared ? .restoredLocalRow(row: fixture.target, window: fixture.target) : nil,
                    check: scope, guardOperation: {
                        stages.append("guard")
                        if mode == .cancelled { throw CancellationError() }
                    })
                try capture.afterReadiness(mode != .unavailable)
                // The next boundary must still read the original window.
                if mode == .replaced { try scope() }
                XCTAssertFalse([.blocked, .cancelled, .replaced].contains(mode))
            } catch is CancellationError {
                XCTAssertEqual(mode, .cancelled)
            } catch Stop.blocked {
                XCTAssertTrue(mode == .blocked || mode == .replaced)
            }
            let expected: [String]
            switch mode {
            case .blocked: expected = ["scope"]
            case .cancelled, .single: expected = ["scope", "translation", "guard"]
            case .replaced: expected = ["scope", "translation", "guard", "scope"]
            default: expected = ["scope", "translation", "scope"]
            }
            XCTAssertEqual(stages, expected, "\(mode)")
        }
    }

    func testStartupDocumentSurvivesUnavailableReadBeforePixelsThroughPublicationAndInput() async throws {
        let fixture = Fixture()
        try fixture.identity.beginCapture(fixture.target)
        fixture.next = .unavailable(.cannotComplete)
        try fixture.identity.prepareForPixels()
        try fixture.screen.validate(fixture.mapping)
        try fixture.identity.validateObservation()
        try fixture.screen.validate(fixture.mapping)
        let entry = NativeCapture.Entry(
            binding: ["capture": "original"], surface: .init(
                owner: .current, window: "window", scope: "scope", parent: nil, element: fixture.target, native: nil),
            screen: fixture.screen, mapping: fixture.mapping, windowAttributes: [:])
        let unit = NativePointerUnit(capture: .init(entry: entry, mapping: fixture.mapping, blocked: []))
        XCTAssertEqual(try unit.resolvingCaptureTranslation().window.id, fixture.mapping.id)
        fixture.result = .value("file:///B")
        XCTAssertThrowsError(try unit.resolvingCaptureTranslation()) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }
    }

    func testSampledImageSuppliesOnlyItsOwnUnitAndStillReadsCurrentGeometryAndDocument() async throws {
        let fixture = Fixture()
        try fixture.identity.beginCapture(fixture.target)
        let entry = NativeCapture.Entry(
            binding: ["capture": "original"], surface: .init(
                owner: .current, window: "window", scope: "scope", parent: nil, element: fixture.target, native: nil),
            screen: fixture.screen, mapping: fixture.mapping, windowAttributes: [:])
        var reads = 0
        var modal = [String]()
        func current() -> NativeCapture.InputScope {
            reads += 1
            return .init(entry: entry, blocked: modal)
        }
        func live(_ wire: [String: Any]) throws -> NativeCapture.Input {
            XCTAssertEqual(wire["capture"] as? String, "original")
            return try current().input()
        }
        let first = NativeInputBinding(current())
        let moved = fixture.mapping.frame.offsetBy(dx: 64, dy: -18)
        fixture.row?[kCGWindowBounds as String] = moved.dictionaryRepresentation
        let unit = try first.unit.resolveCapture(live)
        XCTAssertEqual(unit.mapping.frame, moved)
        XCTAssertTrue(unit.blocked.isEmpty)
        XCTAssertEqual(reads, 1)
        modal = ["sheet"]
        let next = NativeInputBinding(current())
        XCTAssertEqual(try next.unit.resolveCapture(live).blocked, modal)
        XCTAssertEqual(reads, 2)
        let unsampled = NativeInputBinding(wire: entry.binding, blocked: [], node: nil)
        XCTAssertEqual(try unsampled.unit.resolveCapture(live).blocked, modal)
        XCTAssertEqual(reads, 3)
        let last = NativeInputBinding(current())
        fixture.result = .value("file:///B")
        XCTAssertThrowsError(try last.unit.resolveCapture(live)) {
            XCTAssertEqual(($0 as? DriverError)?.code, .staleTarget)
        }
        XCTAssertEqual(reads, 4)
        XCTAssertEqual(fixture.windowReads, 3)
    }

    func testTransientInputEvidenceRecoversWithoutAnotherScreenshotAndPersistentFailureKeepsBinding() async throws {
        let fixture = Fixture()
        try fixture.identity.beginCapture(fixture.target)
        try fixture.identity.prepareForPixels()
        fixture.next = .unavailable(.cannotComplete)
        let before = fixture.reads
        XCTAssertNoThrow(try fixture.screen.validateInputScope())
        XCTAssertEqual(fixture.reads - before, 2)

        for (result, expectedReads): (AXRead<String>, Int) in [
            (.unavailable(.cannotComplete), 2), (.unavailable(.noValue), 2), (.unsupported, 1),
        ] {
            fixture.result = result
            let before = fixture.reads
            XCTAssertThrowsError(try fixture.screen.inputMapping(fixture.mapping)) { error in
                XCTAssertEqual((error as? ClassifiedFailure)?.code, .observationIncomplete)
            }
            XCTAssertEqual(fixture.reads - before, expectedReads)
        }
        fixture.result = .value("file:///A")
        XCTAssertEqual(try fixture.screen.inputMapping(fixture.mapping).frame, fixture.mapping.frame)
        fixture.result = .invalid
        XCTAssertThrowsError(try fixture.screen.validateInputScope()) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }
    }

    func testRefreshedHoverKeepsBothButtonsRelativeToTheOriginalImage() async throws {
        let point = CGPoint(x: 42, y: 95)
        let first = CGSize(width: 96, height: -16)
        for last in [first, CGSize(width: 144, height: 8), .zero] {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target)
            let request = try NativePointerIntent(
                unit: "pointer_sequence", kind: "click",
                parameters: ["x": 24, "y": 36, "button": "left", "count": 1], foreground: false)
            let sequence = try NativePointerEvents(
                request: request, from: point, to: nil, viewport: fixture.mapping.frame.size,
                source: Input.source(), windowID: fixture.mapping.id)
            var mapping = fixture.mapping, image = WindowCapture.PositionedImage()
            var position = false, types = [CGEventType](), delivered = [CGPoint]()
            var motion: UInt32 = 0
            try await sequence.deliver(check: { _, _ in
                if position {
                    mapping = try image.confirm(mapping, screen: fixture.screen)
                    position = false
                }
            }, post: { event, planned in
                let live = image.point(planned)
                BackgroundEvents.addressPointerEvent(event, window: mapping, point: live)
                types.append(event.type)
                delivered.append(event.location)
                if event.type == .mouseMoved {
                    motion += 1
                    let delta = motion == 1 ? first : last
                    let frame = fixture.mapping.frame.offsetBy(dx: delta.width, dy: delta.height)
                    fixture.row?[kCGWindowBounds as String] = frame.dictionaryRepresentation
                }
            }, canRelease: { true }, skipped: { XCTFail() }, onDispatch: {}, onPosted: {},
               willPostPointerPreparation: { _ in }, beforeFirstInput: { _, positioned in position = positioned },
               physicalMotion: { motion }, sleep: { _ in })
            let end = CGPoint(x: point.x + last.width, y: point.y + last.height)
            XCTAssertEqual(types, [.mouseMoved, .mouseMoved, .leftMouseDown, .leftMouseUp])
            XCTAssertEqual(delivered, [point, CGPoint(x: 138, y: 79), end, end])
        }
    }

    func testOnlyOrdinaryPositionedImageClicksAndWheelsCanFollowTheOriginalWindow() async throws {
        enum Mode: CaseIterable { case click, wheel, context, row, unchanged, resize, document, special, right, double, global, content }
        let point = CGPoint(x: 42, y: 95)
        for mode in Mode.allCases {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target)
            let entry = NativeCapture.Entry(
                binding: ["capture": "original"], surface: .init(
                    owner: .current, window: "window", scope: "scope", parent: nil, element: fixture.target, native: nil),
                screen: fixture.screen, mapping: fixture.mapping, windowAttributes: [:])
            let unit = NativePointerUnit(capture: .init(entry: entry, mapping: fixture.mapping, blocked: []),
                                         pointerRequirement: mode == .content ? .contentReceiver : .addressedWindow)
            let parameters: [String: Any] = mode == .wheel
                ? ["x": 24, "y": 36, "direction": "down", "pages": 0.25]
                : ["x": 24, "y": 36, "button": mode == .right ? "right" : "left", "count": mode == .double ? 2 : 1]
            let request = try NativePointerIntent(unit: "pointer_sequence", kind: mode == .wheel ? "scroll" : "click",
                                                  parameters: parameters, foreground: false)
            let events = try NativePointerEvents(request: request, from: point, to: nil, viewport: fixture.mapping.frame.size,
                source: Input.source(), windowID: fixture.mapping.id)
            var preparation = NativeClickWindowPreparation(pointer: unit, point: point, needed: false)
            var contextReady = false
            if mode == .context { preparation.preparePointerContext = { contextReady = true } }
            if mode == .row { preparation.preparedClick = .restoredLocalRow(row: fixture.target, window: fixture.target) }
            let follows = NativeInputAuthorization.$globalInputRequested.withValue(mode == .global) {
                unit.followsImageAfterHover(request, preparedOrRemote: preparation.hasFixedPressPoint || mode == .special)
            }
            var mapping = fixture.mapping
            var image = WindowCapture.PositionedImage()
            var delivered = [CGPoint](), types = [CGEventType](), hovered = false, positioned = false
            var failure: Error?
            do {
                try await events.deliver(check: { _, _ in
                    if positioned, follows {
                        mapping = try image.confirm(mapping, screen: fixture.screen)
                    } else {
                        try fixture.screen.validateInputGeometry(mapping)
                    }
                }, post: { event, planned in
                    if event.type == .mouseMoved {
                        XCTAssertEqual(planned, point)
                        XCTAssertFalse(hovered)
                        XCTAssertEqual(contextReady, mode == .context)
                        hovered = true
                        var moved = fixture.mapping.frame.offsetBy(dx: mode == .unchanged ? 0 : 64, dy: 0)
                        if mode == .resize { moved.size.width += 20 }
                        if mode == .document { fixture.result = .value("file:///different") }
                        fixture.row?[kCGWindowBounds as String] = moved.dictionaryRepresentation
                    } else if [.leftMouseDown, .leftMouseUp, .rightMouseDown, .rightMouseUp, .scrollWheel].contains(event.type) {
                        let current = image.point(planned)
                        BackgroundEvents.addressPointerEvent(event, window: mapping, point: current)
                        types.append(event.type)
                        delivered.append(event.location)
                    }
                }, canRelease: { true }, skipped: { XCTFail() }, onDispatch: {}, onPosted: {},
                   willPostPointerPreparation: { _ in }, preparePointerContext: preparation.preparePointerContext,
                   beforeFirstInput: { _, afterHover in positioned = afterHover }, sleep: { _ in })
            } catch { failure = error }
            XCTAssertTrue(hovered)
            if [.click, .wheel, .context, .unchanged].contains(mode) {
                XCTAssertNil(failure, "\(mode)")
                let expected = CGPoint(x: point.x + (mode == .unchanged ? 0 : 64), y: point.y)
                XCTAssertEqual(types, mode == .wheel ? [.scrollWheel] : [.leftMouseDown, .leftMouseUp])
                XCTAssertEqual(delivered, mode == .wheel ? [expected] : [expected, expected])
            } else {
                XCTAssertEqual((failure as? ClassifiedFailure)?.code, .staleTarget, "\(mode)")
                XCTAssertTrue(types.isEmpty)
            }
        }
    }

    func testWindowDragTranslatesOneImageOnlyBeforeDownAndPreservesHeldScreenPath() async throws {
        enum Change: CaseIterable { case stable, translated, resize, document, movedAgain, absent, foreign }
        let start = CGPoint(x: 42, y: 95), end = CGPoint(x: 85, y: 111)
        for change in Change.allCases {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target)
            let request = try NativePointerIntent(unit: "pointer_sequence", kind: "drag", parameters: [
                "fromX": start.x, "fromY": start.y, "toX": end.x, "toY": end.y,
            ], foreground: false)
            let events = try NativePointerEvents(request: request, from: start, to: end,
                viewport: fixture.mapping.frame.size, source: Input.source(), windowID: fixture.mapping.id, capturedDrag: true)
            // Different x/y scales exercise a separately sized delivery.
            var mapping = WindowGeometry.WindowMapping(
                id: fixture.mapping.id, pid: fixture.mapping.pid, frame: fixture.mapping.frame,
                title: nil, width: 360, height: 125)
            var press = WindowCapture.PositionedImage()
            var moves = [CGPoint](), down = [CGPoint](), up = [CGPoint](), hover = [CGPoint]()
            var verified = 0
            func moveWindow(_ delta: CGFloat) {
                var frame = fixture.mapping.frame.offsetBy(dx: delta, dy: 0)
                if change == .resize { frame.size.width += 20 }
                fixture.row?[kCGWindowBounds as String] = frame.dictionaryRepresentation
            }
            var failure: Error?
            do {
                try await events.deliver(check: { _, held in
                    if !held, !hover.isEmpty {
                        let startReads = fixture.windowReads
                        fixture.onWindowRead = { index in
                            verified = index - startReads
                            if change == .movedAgain, verified == 2 { moveWindow(90) }
                        }
                        defer { fixture.onWindowRead = nil }
                        mapping = try press.confirm(mapping, screen: fixture.screen)
                    } else {
                        try fixture.screen.validateInputGeometry(mapping, continuingDrag: held)
                    }
                }, post: { event, planned in
                    let point = press.point(planned)
                    BackgroundEvents.addressPointerEvent(event, window: mapping, point: point)
                    XCTAssertEqual(event.location, point)
                    XCTAssertEqual(event.getIntegerValueField(CGEventField(rawValue: 51)!), Int64(mapping.id))
                    switch event.type {
                    case .mouseMoved:
                        hover.append(point)
                        if change != .stable { moveWindow(72) }
                        if change == .document { fixture.result = .value("file:///different") }
                        if change == .foreign { fixture.row?[kCGWindowOwnerPID as String] = 7822 }
                        if change == .absent { fixture.row = nil }
                    case .leftMouseDown:
                        down.append(point)
                        moveWindow(160)
                    case .leftMouseDragged: moves.append(point)
                    case .leftMouseUp: up.append(point)
                    default: break
                    }
                }, canRelease: { true }, skipped: { XCTFail() }, onDispatch: {}, onPosted: {}, sleep: { _ in })
            } catch { failure = error }
            XCTAssertEqual(hover, [start])
            if change == .translated || change == .stable {
                let delta: CGFloat = change == .translated ? 72 : 0
                let first = CGPoint(x: start.x + delta, y: start.y), last = CGPoint(x: end.x + delta, y: end.y)
                XCTAssertNil(failure)
                XCTAssertEqual(mapping.width, 360)
                XCTAssertEqual(mapping.height, 125)
                let pixel = CGPoint(x: 43.2, y: 35.9375)
                let actual = try NativeCapturedPointerPlan(mapping: mapping).point(pixel)
                XCTAssertEqual(actual.x, first.x, accuracy: 0.000001)
                XCTAssertEqual(actual.y, first.y, accuracy: 0.000001)
                XCTAssertEqual(down, [first])
                XCTAssertEqual(moves.first, first)
                XCTAssertEqual(moves.last, last)
                XCTAssertEqual(up, [last])
                XCTAssertEqual(verified, change == .translated ? 2 : 1)
            } else {
                XCTAssertNotNil(failure)
                XCTAssertTrue(down.isEmpty && moves.isEmpty && up.isEmpty)
            }
        }
    }

    func testStagedImageDragDoesNotPressAnotherDocumentOrSendPastReplacement() async throws {
        enum Mode { case unchanged, hover, mid, temporary, noDocument, unavailable }
        for mode in [Mode.unchanged, .hover, .mid, .temporary, .noDocument, .unavailable] {
            let fixture = Fixture()
            if mode == .noDocument { fixture.result = .unsupported }
            try fixture.identity.beginCapture(fixture.target)
            let entry = NativeCapture.Entry(
                binding: ["capture": "original"], surface: .init(
                    owner: .current, window: "window", scope: "scope", parent: nil, element: fixture.target, native: nil),
                screen: fixture.screen, mapping: fixture.mapping, windowAttributes: [:])
            let unit = NativePointerUnit(capture: .init(entry: entry, mapping: fixture.mapping, blocked: []))
            let scope = NativeDragSession.Scope(session: "s", instance: "i", rootWindow: "w", surface: "v")
            let session = NativeDragSession()
            let id = UUID().uuidString
            var posted = [CGEventType](), points = [CGPoint](), released = 0
            var failure: Error?
            func check() throws {
                try unit.validateDragDocument(continuing: posted.contains(.leftMouseDown))
            }
            do {
                try await session.begin(
                    parameters: ["gestureId": id, "x": 54, "y": 108, "timeoutMs": 5000],
                    source: Input.source(), takeDesktop: { { released += 1 } }, check: check, onDispatch: {},
                    post: { event in
                        posted.append(event.type)
                        points.append(event.location)
                        if event.type == .mouseMoved {
                            if mode == .hover || mode == .noDocument { fixture.result = .value("file:///B") }
                            if mode == .unavailable { fixture.result = .unavailable(.cannotComplete) }
                        }
                        if event.type == .leftMouseDown, mode == .temporary {
                            fixture.result = .unavailable(.cannotComplete)
                        }
                        if mode == .mid, posted.filter({ $0 == .leftMouseDragged }).count == 3 {
                            fixture.result = .value("file:///B")
                        }
                    }, postRelease: { _ in }, onPosted: {}, scope: scope, windowID: entry.mapping.id)
                try await session.move(
                    parameters: ["gestureId": id, "x": 94, "y": 108], check: check, onDispatch: {}, onPosted: {},
                    scope: scope, windowID: entry.mapping.id)
            } catch { failure = error }
            _ = try await session.end(parameters: ["gestureId": id], onDispatch: {}, onPosted: {}, scope: scope)
            XCTAssertEqual(released, 1)
            if mode == .hover || mode == .unavailable {
                XCTAssertEqual(posted, [.mouseMoved])
                XCTAssertEqual((failure as? ClassifiedFailure)?.code, mode == .hover ? .staleTarget : .observationIncomplete)
            } else {
                XCTAssertEqual(posted.first, .mouseMoved)
                XCTAssertEqual(posted.filter { $0 == .leftMouseDown }.count, 1)
                XCTAssertEqual(posted.filter { $0 == .leftMouseUp }.count, 1)
                XCTAssertEqual(posted.filter { $0 == .leftMouseDragged }.count, mode == .mid ? 3 : 6)
                XCTAssertEqual(points.last, CGPoint(x: mode == .mid ? 70 : 94, y: 108))
                if mode == .mid { XCTAssertEqual((failure as? ClassifiedFailure)?.code, .staleTarget) }
                else { XCTAssertNil(failure) }
            }
            if mode == .noDocument { XCTAssertEqual(fixture.reads, 1) }
        }
    }

    func testHeldCapturedDragKeepsExactRecipientDuringUnavailableDocumentObservation() async throws {
        enum Change { case afterDown, replacement, windowGone, blocked, beforeDown }
        let start = CGPoint(x: 42, y: 95), end = CGPoint(x: 85, y: 111)
        for change in [Change.afterDown, .replacement, .windowGone, .blocked, .beforeDown] {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target)
            let request = try NativePointerIntent(unit: "pointer_sequence", kind: "drag", parameters: [
                "fromX": start.x, "fromY": start.y, "toX": end.x, "toY": end.y,
            ], foreground: false)
            let events = try NativePointerEvents(request: request, from: start, to: end,
                viewport: fixture.mapping.frame.size, source: Input.source(), windowID: fixture.mapping.id)
            var eventWindow = fixture.mapping
            var moves = [CGPoint](), downs = [CGPoint](), ups = [CGPoint]()
            var error: Error?
            if change == .beforeDown { fixture.result = .unavailable(.cannotComplete) }
            do {
                try await events.deliver(check: { _, held in
                    try ValidateNativePointerEventPass.run(kind: .drag, continuingDrag: held,
                        guardOperation: { try RequestDiagnostics.checkCancellation() },
                        checkTarget: {
                            try fixture.screen.validateInputScope(continuingDrag: held)
                            if held, change == .blocked { throw DriverError("modal shown", code: .blockedByModal) }
                        }, queryRecipient: {
                            eventWindow = try fixture.screen.validateInputGeometry(fixture.mapping, continuingDrag: held)
                        }, queryReadiness: { true }, checkPhysicalInput: {},
                        unavailable: { DriverError("test readiness changed", code: .inputUnavailable) })
                }, post: { event, point in
                    BackgroundEvents.addressPointerEvent(event, window: eventWindow, point: point)
                    XCTAssertEqual(event.location, point)
                    XCTAssertEqual(event.getIntegerValueField(CGEventField(rawValue: 51)!), Int64(fixture.mapping.id))
                    switch event.type {
                    case .leftMouseDown:
                        downs.append(point)
                        fixture.result = change == .replacement ? .value("file:///B") : .unavailable(.cannotComplete)
                        if change == .windowGone { fixture.row = nil }
                    case .leftMouseDragged: moves.append(point)
                    case .leftMouseUp: ups.append(point)
                    default: break
                    }
                }, canRelease: { true }, skipped: { XCTFail("test process can still release") }, onDispatch: {}, onPosted: {})
            } catch let failure { error = failure }

            switch change {
            case .afterDown:
                XCTAssertNil(error)
                XCTAssertEqual(downs, [start])
                XCTAssertEqual(moves.first, start)
                XCTAssertEqual(moves.last, end)
                XCTAssertEqual(ups, [end])
            case .replacement:
                XCTAssertEqual((error as? ClassifiedFailure)?.code, .staleTarget)
                XCTAssertEqual(downs, [start])
                XCTAssertTrue(moves.isEmpty)
                XCTAssertEqual(ups, [start])
            case .windowGone:
                XCTAssertTrue(error is ObservationChanged)
                XCTAssertEqual(downs, [start])
                XCTAssertTrue(moves.isEmpty)
                XCTAssertEqual(ups, [start])
            case .blocked:
                XCTAssertEqual((error as? ClassifiedFailure)?.code, .blockedByModal)
                XCTAssertEqual(downs, [start])
                XCTAssertTrue(moves.isEmpty)
                XCTAssertEqual(ups, [start])
            case .beforeDown:
                XCTAssertEqual((error as? ClassifiedFailure)?.code, .observationIncomplete)
                XCTAssertTrue(downs.isEmpty && moves.isEmpty && ups.isEmpty)
            }
        }
    }

    func testOrdinaryWindowWithoutDocumentStillSuppliesImageCoordinates() async throws {
        let fixture = Fixture()
        fixture.result = .unsupported
        try fixture.identity.beginCapture(fixture.target)
        try fixture.identity.prepareForPixels()
        try fixture.screen.validate(fixture.mapping)
        let visual = try fixture.screen.inputMapping(fixture.mapping)
        XCTAssertEqual(try NativeCapturedPointerPlan(mapping: visual).point(CGPoint(x: 50, y: 40)),
                       CGPoint(x: 43, y: 92))
    }

    func testFreshCaptureCanRetryWhenExactWindowMovesBeforeDelivery() async throws {
        let fixture = Fixture()
        try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
        let moved = fixture.mapping.frame.offsetBy(dx: 45, dy: -17)
        var attempt = fixture.mapping
        var attempts = 0
        var scopeChecks = 0
        var rejectedFrames = [CGRect]()
        let delivered = try await WindowCaptureRetry.run(
            maximumAttempts: 2, check: {},
            validateOriginalScope: {
                scopeChecks += 1
                try fixture.identity.validateObservation()
                attempt = try fixture.identity.captureBasis(fixture.mapping)
            },
            permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }
        ) {
            attempts += 1
            fixture.row?[kCGWindowBounds as String] = moved.dictionaryRepresentation
            do { try fixture.screen.validate(attempt) }
            catch {
                rejectedFrames.append(attempt.frame)
                throw error
            }
            return attempt
        }
        XCTAssertEqual(attempts, 2)
        XCTAssertEqual(scopeChecks, 1)
        XCTAssertEqual(rejectedFrames, [fixture.mapping.frame])
        XCTAssertEqual(delivered.id, fixture.mapping.id)
        XCTAssertEqual(delivered.frame, moved)
        XCTAssertEqual(try NativeCapturedPointerPlan(mapping: delivered).point(CGPoint(x: 50, y: 40)),
                       CGPoint(x: 88, y: 75))
    }

    func testFreshWindowCaptureReacquiresResizedWindowWithinOriginalBudget() async throws {
        for cutoffDuringFirstCapture in [false, true] {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
            let resized = CGRect(x: 63, y: 55, width: 300, height: 120)
            let clock = OSAllocatedUnfairLock(initialState: 0.0)
            let budget = ObservationBudget(deadline: 10, startedAt: 0, clock: { clock.withLock { $0 } })
            var attempt = fixture.mapping
            var scopeChecks = 0
            var fetched = [CGRect]()
            do {
                let delivered = try await RequestDiagnostics.$observationBudget.withValue(budget) {
                    try await WindowCaptureRetry.run(
                        maximumAttempts: 2, check: RequestDiagnostics.checkObservationBudget,
                        validateOriginalScope: {
                            scopeChecks += 1
                            try fixture.identity.validateObservation()
                            attempt = try fixture.identity.captureBasis(fixture.mapping)
                        }, permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }
                    ) {
                        // Model the fresh ScreenCaptureKit frame and the pixel dimensions of that acquisition.
                        let frame = attempt.frame
                        let acquired = WindowGeometry.WindowMapping(
                            id: attempt.id, pid: attempt.pid, frame: frame, title: attempt.title,
                            width: Int(frame.width / 2), height: Int(frame.height / 2))
                        fetched.append(frame)
                        if fetched.count == 1 {
                            fixture.row?[kCGWindowBounds as String] = resized.dictionaryRepresentation
                            if cutoffDuringFirstCapture { clock.withLock { $0 = 9.75 } }
                        }
                        try fixture.screen.validateDelivery(
                            acquired, collectAttributes: {}, validateScope: {}, validateOriginalWindow: {})
                        return acquired
                    }
                }
                XCTAssertFalse(cutoffDuringFirstCapture, "fresh collection cannot begin in the finalization reserve")
                XCTAssertEqual(delivered.id, fixture.mapping.id)
                XCTAssertEqual(delivered.pid, fixture.mapping.pid)
                XCTAssertEqual(delivered.frame, resized)
                XCTAssertEqual(delivered.width, 150)
                XCTAssertEqual(delivered.height, 60)
                XCTAssertEqual(try NativeCapturedPointerPlan(mapping: delivered).point(CGPoint(x: 50, y: 40)),
                               CGPoint(x: 163, y: 135))
            } catch {
                guard cutoffDuringFirstCapture else { throw error }
                XCTAssertTrue(error is ObservationBudgetExceeded)
            }
            XCTAssertEqual(scopeChecks, cutoffDuringFirstCapture ? 0 : 1)
            XCTAssertEqual(fetched, cutoffDuringFirstCapture ? [fixture.mapping.frame] : [fixture.mapping.frame, resized])
            XCTAssertThrowsError(try fixture.screen.inputMapping(fixture.mapping)) { error in
                XCTAssertEqual((error as? ObservationChanged)?.code, .staleTarget)
            }
        }
    }

    func testFinalDeliveryChecksOriginalWindowAfterReadingOptionalAXAttributes() async throws {
        enum Change: CaseIterable { case translation, document, scope }
        for change in Change.allCases {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
            var admitted = true
            XCTAssertThrowsError(try fixture.screen.validateDelivery(fixture.mapping, collectAttributes: {
                switch change {
                case .translation:
                    fixture.row?[kCGWindowBounds as String] =
                        fixture.mapping.frame.offsetBy(dx: 12, dy: -5).dictionaryRepresentation
                case .document: fixture.result = .value("file:///B")
                case .scope: admitted = false
                }
            }, validateScope: {
                if !admitted { throw DriverError("original capture scope ended", code: .staleTarget) }
            }, validateOriginalWindow: {}), "\(change)") { error in
                switch change {
                case .translation: XCTAssertTrue(error is WindowCapturePending)
                case .document, .scope: XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
                }
            }
        }
        let unchanged = Fixture()
        try unchanged.identity.beginCapture(unchanged.target, nativeTarget: unchanged.mapping)
        var sampled = false
        try unchanged.screen.validateDelivery(unchanged.mapping, collectAttributes: {
            sampled = true
        }, validateScope: {
            XCTAssertTrue(sampled)
        }, validateOriginalWindow: {})
    }

    func testFinalDeliveryUsesPostAttributeDeclarationForAnOriginalOffscreenFrame() async throws {
        enum State: CaseIterable { case closed, minimized, declarationUnknown, originalStillListed, visible }
        let sibling = AXUIElementCreateApplication(7822)
        for state in State.allCases {
            let fixture = Fixture()
            fixture.row?[kCGWindowIsOnscreen as String] = state == .visible
            try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
            var attributesRead = false
            var declarationSamples = [Bool]()
            var minimizedSamples = 0
            func deliver() throws {
                try fixture.screen.validateDelivery(fixture.mapping, collectAttributes: {
                    // The document getter and old WindowServer row can both
                    // still answer while the original leaves AXWindows.
                    attributesRead = true
                }, validateScope: {}, validateOriginalWindow: {
                    let onScreen = fixture.row?[kCGWindowIsOnscreen as String] as? Bool
                    try WindowCaptureDeclaration.requireCurrent(
                        fixture.mapping.id, target: fixture.target, onScreen: onScreen, hidden: false,
                        readWindows: {
                            declarationSamples.append(attributesRead)
                            guard attributesRead else { return .value([fixture.target] as CFArray) }
                            if state == .declarationUnknown { return .unavailable(.cannotComplete) }
                            if state == .originalStillListed { return .value([fixture.target] as CFArray) }
                            return .value([sibling] as CFArray)
                        }, readMinimized: {
                            minimizedSamples += 1
                            return .value(state == .minimized ? kCFBooleanTrue : kCFBooleanFalse)
                        }, nativeID: { _ in fixture.mapping.id + 1 })
                })
            }
            if state == .closed {
                XCTAssertThrowsError(try deliver()) { error in
                    XCTAssertEqual((error as? DriverError)?.code, .observationIncomplete)
                }
            } else {
                XCTAssertNoThrow(try deliver(), "\(state)")
            }
            XCTAssertEqual(declarationSamples, state == .visible ? [] : [true], "\(state)")
            XCTAssertEqual(minimizedSamples, state == .closed || state == .minimized ? 1 : 0, "\(state)")
        }
    }

    func testFreshCaptureCannotRetryOwnerLossClosedWindowOrNewDocument() async throws {
        enum Change: CaseIterable { case owner, closed, document }
        for change in Change.allCases {
            let fixture = Fixture()
            try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
            let frame = fixture.mapping.frame.offsetBy(dx: 45, dy: -17)
            var attempts = 0
            switch change {
            case .owner: fixture.row?[kCGWindowOwnerPID as String] = fixture.mapping.pid + 1
            case .closed: fixture.row = nil
            case .document: fixture.result = .value("file:///B")
            }
            fixture.row?[kCGWindowBounds as String] = frame.dictionaryRepresentation
            do {
                try await WindowCaptureRetry.run(
                    maximumAttempts: 2, check: {}, validateOriginalScope: {
                        XCTFail("terminal \(change) reached capture recovery")
                    }, permits: { WindowCaptureRetry.permits($0, originalWindowKnown: true) }
                ) {
                    attempts += 1
                    try fixture.screen.validate(fixture.mapping)
                }
                XCTFail("capture delivered after \(change)")
            } catch {
                XCTAssertFalse(WindowCaptureRetry.permits(error, originalWindowKnown: true))
            }
            XCTAssertEqual(attempts, 1, "\(change)")
        }
    }

    func testExpiredOptionalAXProxyLeavesExactVisibleWindowCapturable() async throws {
        for expiresAtStartup in [true, false] {
            let fixture = Fixture()
            fixture.result = expiresAtStartup ? .invalid : .unsupported
            try fixture.identity.beginCapture(fixture.target, nativeTarget: fixture.mapping)
            fixture.result = .invalid
            try fixture.identity.prepareForPixels(nativeTarget: fixture.mapping)
            try fixture.screen.validate(fixture.mapping)
            XCTAssertEqual(try fixture.screen.inputMapping(fixture.mapping).id, fixture.mapping.id)

            // A closed window can leave a matching but offscreen pixel buffer.
            fixture.row?[kCGWindowIsOnscreen as String] = false
            XCTAssertThrowsError(try fixture.screen.validate(fixture.mapping)) { error in
                XCTAssertEqual((error as? DriverError)?.code, .observationIncomplete)
            }
        }
    }

    func testExpiredAXProxyNeedsIndependentLiveWindowAndNoPinnedDocument() async throws {
        let axOnly = Fixture()
        axOnly.result = .invalid
        XCTAssertThrowsError(try axOnly.identity.beginCapture(axOnly.target)) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }

        for (property, replacement): (String, Any?) in [
            (kCGWindowIsOnscreen as String, nil),
            (kCGWindowIsOnscreen as String, false),
            (kCGWindowNumber as String, 93),
            (kCGWindowOwnerPID as String, 7822),
            (kCGWindowBounds as String, CGRect(x: 20, y: 72, width: 200, height: 80).dictionaryRepresentation),
        ] {
            let conflict = Fixture()
            conflict.row?[property] = replacement
            conflict.result = .invalid
            XCTAssertThrowsError(try conflict.identity.beginCapture(conflict.target, nativeTarget: conflict.mapping),
                                 property) { error in
                XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
            }
        }

        let documentWindow = Fixture()
        try documentWindow.identity.beginCapture(documentWindow.target, nativeTarget: documentWindow.mapping)
        documentWindow.result = .invalid
        XCTAssertThrowsError(try documentWindow.identity.prepareForPixels(nativeTarget: documentWindow.mapping)) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }
    }

    func testDocumentFirstObtainedBeforePixelsIsRetainedAcrossCaptureAndInput() async throws {
        let fixture = Fixture()
        fixture.result = .unavailable(.cannotComplete)
        try fixture.identity.beginCapture(fixture.target)
        fixture.result = .value("file:///A")
        try fixture.identity.prepareForPixels()
        fixture.next = .unavailable(.cannotComplete)
        try fixture.screen.validate(fixture.mapping)
        fixture.result = .value("file:///B")
        XCTAssertThrowsError(try fixture.screen.validate(fixture.mapping)) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }
    }

    func testCancellationDuringFailedGetterStopsBeforeSecondRead() async throws {
        let fixture = Fixture()
        try fixture.identity.beginCapture(fixture.target)
        let before = fixture.reads
        fixture.cancelOnRead = true
        fixture.result = .unavailable(.cannotComplete)
        let cancelled = await Task { @MainActor in
            do {
                try fixture.screen.validateInputScope()
                return false
            } catch { return error is CancellationError }
        }.value
        XCTAssertTrue(cancelled)
        XCTAssertEqual(fixture.reads - before, 1)
    }
}
