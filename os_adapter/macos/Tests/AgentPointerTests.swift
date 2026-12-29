// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import QuartzCore
import XCTest

@testable import ComputerUseDriver

final class AgentPointerTests: XCTestCase {
    func testArrowAndRoleArtFitPaddedCanvasWithoutMovingHotspot() throws {
        let span = AgentPointerAssets.path().boundingBoxOfPath.width * AgentPointerAssets.displayScale
        XCTAssertTrue((16...20).contains(span))
        let surface = CGRect(x: -100, y: 45, width: 100, height: 18)
        let canvas = AgentPointerGeometry.canvas(surface)
        let roles = try XCTUnwrap(AgentPointerRoles.load(from: folder))
        let nose = AgentPointerAssets.hotspot
        let ratio = 56 / AgentPointerAssets.size.width
        for tip in Array(roles.glyphs.values) + [[nose.x * ratio, nose.y * ratio]] {
            let side = AgentPointerAssets.size.width * AgentPointerAssets.displayScale
            for x in [surface.minX, surface.maxX] {
                for y in [surface.minY, surface.maxY] {
                    let art = CGRect(x: x - tip[0] * side / 56, y: y - tip[1] * side / 56, width: side, height: side)
                    XCTAssertTrue(canvas.contains(art))
                }
            }
        }
    }

    @MainActor func testSemanticFeedbackHasNoDuplicateArrowOrRole() throws {
        let view = AgentPointerAppearance(folder: folder)
        view.showPointer(true, role: "text")
        XCTAssertEqual(view.visibleRole, "text")
        view.showPointer(false, role: "text")
        XCTAssertNil(view.visibleRole)
        let glyph = try XCTUnwrap(view.layer.sublayers?.first?.sublayers?.first { !($0 is CAShapeLayer) })
        XCTAssertTrue(glyph.isHidden)
        view.showPointer(true, role: "hover")
        XCTAssertFalse(glyph.isHidden)
        XCTAssertNil(view.visibleRole)
    }

    @MainActor func testScreenEdgesAndDisplaySeamsKeepArrowTipFixed() throws {
        let screen = CGRect(x: 0, y: 0, width: 1280, height: 800)
        let near = CGPoint(x: 1279, y: 1)
        let edge = AgentPointerGeometry.orientation(at: near, screens: [screen])
        XCTAssertEqual(edge, CGAffineTransform(scaleX: -1, y: -1))
        let joint = AgentPointerGeometry.orientation(at: CGPoint(x: 1279, y: 60),
            screens: [screen, screen.offsetBy(dx: 1280, dy: 0)])
        XCTAssertEqual(joint, .identity)
        let host = CALayer()
        let view = AgentPointerAppearance(folder: folder)
        host.addSublayer(view.layer)
        let layers = try XCTUnwrap(view.layer.sublayers?.first?.sublayers)
        let body = try XCTUnwrap(layers.first { !($0 is CAShapeLayer) }?.sublayers?.first)
        let tip = AgentPointerAssets.hotspot
        let point = CGPoint(x: tip.x, y: body.bounds.height - tip.y)
        for scale: CGFloat in [1, 2] {
            for flip in [edge, joint] {
                view.orientArrow(flip)
                view.moveTo(near, animated: false, scale: scale)
                XCTAssertEqual(body.convert(point, to: host).x, near.x, accuracy: 0.001)
                XCTAssertEqual(body.convert(point, to: host).y, near.y, accuracy: 0.001)
            }
        }
    }

    private var folder: URL {
        URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
            .appendingPathComponent("Resources/agent-pointer")
    }

    @MainActor func testPaperPlaneMatchesStandardCursorSizeInScreenPoints() {
        let host = CALayer()
        let view = AgentPointerAppearance(folder: folder)
        host.addSublayer(view.layer)
        // Measure the visible body without the translucent halo or canvas padding.
        let body = AgentPointerAssets.path().boundingBoxOfPath
        for scale: CGFloat in [1, 2] {
            view.moveTo(.zero, animated: false, scale: scale)
            let frame = view.layer.convert(body, to: host)
            XCTAssertEqual(max(frame.width, frame.height), 16, accuracy: 2)
        }
    }

    @MainActor func testDisplayScaleKeepsThePaperPlaneAndTextHotspotsFixed() throws {
        let host = CALayer()
        let view = AgentPointerAppearance(folder: folder)
        host.addSublayer(view.layer)
        let target = CGPoint(x: 80, y: 90)
        view.moveTo(target, animated: false, scale: 2)
        let layers = try XCTUnwrap(view.layer.sublayers?.first?.sublayers)
        let art = try XCTUnwrap(layers.first { !($0 is CAShapeLayer) }?.sublayers?.first)
        let tip = AgentPointerAssets.hotspot
        let nose = CGPoint(x: tip.x, y: art.bounds.height - tip.y)
        XCTAssertEqual(art.convert(nose, to: host).x, target.x, accuracy: 0.001)
        XCTAssertEqual(art.convert(nose, to: host).y, target.y, accuracy: 0.001)
        let side = AgentPointerAssets.size.width * AgentPointerAssets.displayScale
        XCTAssertEqual(art.convert(art.bounds, to: host).width, side, accuracy: 0.001)
        XCTAssertEqual(art.contentsScale, 2 * AgentPointerAssets.displayScale, accuracy: 0.001)
        view.show("text")
        let text = try XCTUnwrap(view.layer.sublayers?.last)
        let frame = text.convert(text.bounds, to: host)
        XCTAssertEqual(frame.width, side, accuracy: 0.001)
        XCTAssertEqual(frame.midX, target.x, accuracy: 0.001)
        XCTAssertEqual(frame.midY, target.y, accuracy: 0.001)
    }

    @MainActor func testAllRoleImagesAndSafeMissingAssetFallback() throws {
        let rules = try XCTUnwrap(AgentPointerRoles.load(from: folder))
        XCTAssertEqual(rules.glyphs.count, 30)
        let view = AgentPointerAppearance(folder: folder)
        for (name, tip) in rules.glyphs {
            view.show(name)
            XCTAssertEqual(view.visibleRole, name)
            let glyph = try XCTUnwrap(view.layer.sublayers?.last)
            XCTAssertEqual(glyph.frame.minX + tip[0] * glyph.frame.width / 56, 0, accuracy: 0.001)
            XCTAssertEqual(glyph.frame.maxY - tip[1] * glyph.frame.height / 56, 0, accuracy: 0.001)
            XCTAssertNotNil(glyph.contents as Any?)
        }
        view.show("wait")
        XCTAssertNotNil(view.layer.sublayers?.last?.animation(forKey: "spin"))
        view.setReducedMotion(true)
        XCTAssertNil(view.layer.sublayers?.last?.animation(forKey: "spin"))
        view.show(nil)
        XCTAssertFalse(try XCTUnwrap(view.layer.sublayers?.first).isHidden)
        let unavailable = AgentPointerAppearance(folder: nil)
        unavailable.show("text")
        XCTAssertNil(unavailable.visibleRole)
        XCTAssertFalse(try XCTUnwrap(unavailable.layer.sublayers?.first).isHidden)
    }

    @MainActor func testRoleSelectionRetainsGestureAndDistinguishesDrop() {
        let resolve = AgentPointerCursor.resolve
        XCTAssertEqual(resolve(.active, "text", "link", 0, false, false), "text")
        XCTAssertEqual(resolve(.active, "text", "vertical-text", 0, false, false), "vertical-text")
        for cue in ["copy", "context-menu", "help", "zoom-in", "zoom-out"] {
            XCTAssertEqual(resolve(.active, cue, "link", 0, false, false), cue)
        }
        XCTAssertNil(resolve(.active, "text", "link", 0, true, false))
        XCTAssertNil(resolve(.pressed, "text", "link", 2, false, false))
        XCTAssertEqual(resolve(.dragging, nil, "not-allowed", 2, false, false), "no-drop")
        XCTAssertEqual(resolve(.active, nil, nil, 0, false, true), "drop")
        XCTAssertEqual(resolve(.active, nil, nil, 0.65, false, false), "progress")
        XCTAssertEqual(resolve(.active, "hover", nil, 1.8, false, false), "wait")
        XCTAssertEqual(resolve(.idle, "hover", nil, 0, false, false), "hover")
    }

    @MainActor func testSingleDirectionResizesHaveTheSameAxisAsTheirBidirectionalVariants() throws {
        if #available(macOS 15, *) {
            // Match the helper's AppKit initialization before loading the named system images.
            _ = NSApplication.shared
            let known = AgentPointerCursor.standard
            for (cursor, axis) in [(NSCursor.columnResize(directions: .left), "col-resize"),
                                   (NSCursor.columnResize(directions: .right), "col-resize"),
                                   (NSCursor.rowResize(directions: .up), "row-resize"),
                                   (NSCursor.rowResize(directions: .down), "row-resize")] {
                let image = try XCTUnwrap(cursor.image.tiffRepresentation)
                XCTAssertTrue(known.contains { $0.1 == axis && $0.0.image.tiffRepresentation == image })
            }
        }
    }

    private func observation(_ node: NativeObservationEncoding.PublishedNode) throws -> NativePointerActivity.Event {
        let graph = NativeObservationEncoding.Publication(
            session: "session", roots: [node.id], nodes: [node], read: [:], metadataValues: [])
        return .observation(try XCTUnwrap(NativeObservationLine.encode(graph, id: 1, session: "session", version: 6)))
    }

    private func begin(_ id: UInt64, _ kind: String, key: String? = nil) -> NativePointerActivity.Event {
        .begin(id, kind: kind, key: key, global: false, button: "left", count: 1,
               direction: kind == "scroll" ? "down" : nil)
    }

    func testInvalidObservationOnlyLosesTheHint() throws {
        var publisher = AgentPointerPublisher(roles: .load(from: folder))
        XCTAssertNil(publisher.frame(.observation(Data("truncated".utf8)), now: 0))
        _ = publisher.frame(begin(1, "click"), now: 1)
        let point = CGPoint(x: 51, y: 92)
        let event = NativePointerActivity.Event.posted(1, .leftMouseDown, point, nil, "click", 1)
        XCTAssertEqual(publisher.frame(event, now: 2)?.point, point)
        XCTAssertEqual(publisher.frame(.finish(1, true), now: 3)?.success, true)
    }

    @MainActor func testHeldSessionReportsLostRecipientAfterLeaseCleanup() async throws {
        let (stream, sink) = AsyncStream<NativePointerActivity.Event>.makeStream()
        let activity = NativePointerActivity.Operation(sink, generation: 8)
        let owner = NativeDragSession(), identifier = UUID().uuidString
        let source = try XCTUnwrap(CGEventSource(stateID: .privateState))
        var released = false
        try await NativePointerActivity.$current.withValue(activity) {
            try await owner.begin(
                parameters: ["gestureId": identifier, "x": 50, "y": 80, "timeoutMs": 4000],
                source: source, takeDesktop: { { released = true } }, check: {}, onDispatch: {},
                post: { _ in }, postRelease: { _ in }, onPosted: {}, releaseEvent: { _, _ in false })
        }
        _ = try await owner.end(parameters: ["gestureId": identifier], onDispatch: {}, onPosted: {
            XCTFail("The absent recipient never received an up")
        })
        XCTAssertTrue(released)
        sink.finish()
        var publisher = AgentPointerPublisher(roles: nil)
        var frames = [AgentPointerFrame]()
        for await event in stream {
            if let frame = publisher.frame(event, now: 1) { frames.append(frame) }
        }
        XCTAssertEqual(frames.first?.kind, .down)
        XCTAssertEqual(frames.last?.kind, .ended)
        XCTAssertEqual(frames.last?.generation, 8)
        XCTAssertEqual(frames.last?.success, false)
    }

    func testNoUserPayloadOrRequeryForTextAndShortcuts() throws {
        let rules = try XCTUnwrap(AgentPointerRoles.load(from: folder))
        var publisher = AgentPointerPublisher(roles: rules)
        typealias Graph = NativeObservationEncoding
        let node = Graph.PublishedNode(id: "private-reference", properties: [
            .field(.init(namespace: "macos.ax", name: "AXRole", capturedValue: .string("AXTextField"))),
            .field(.init(namespace: "macos.ax", name: "AXPosition", capturedValue: .point(40, 50))),
            .field(.init(namespace: "macos.ax", name: "AXSize", capturedValue: .size(120, 30))),
            .field(.init(namespace: "macos.ax", name: "AXValue", capturedValue: .string("secret")))
        ])
        XCTAssertNil(publisher.frame(try observation(node), now: 0))
        for intent in ["insert", "replace", "paste"] {
            let cue = publisher.frame(begin(1, intent), now: 1)
            XCTAssertEqual(cue?.role, "text")
        }
        let shortcut = publisher.frame(begin(1, "key", key: "super+c"), now: 2)
        XCTAssertEqual(shortcut?.role, "copy")
        _ = publisher.frame(begin(1, "click"), now: 3)
        let aim = NativePointerActivity.Event.target(1, node.id, nil)
        let cue = try XCTUnwrap(publisher.frame(aim, now: 3))
        XCTAssertEqual(cue.point, CGPoint(x: 100, y: 65))
        XCTAssertEqual(cue.role, "text")
        let payload = String(decoding: try JSONEncoder().encode(cue), as: UTF8.self)
        XCTAssertFalse(payload.contains("secret") || payload.contains("private-reference"))
        XCTAssertNil(publisher.frame(aim, now: 4))
        _ = publisher.frame(begin(1, "click"), now: 31)
        XCTAssertNil(publisher.frame(aim, now: 31)?.point)
        XCTAssertNotNil(publisher.frame(.posted(1, .mouseMoved, .zero, nil, "click", 1), now: 31))
    }

    @MainActor func testPreparationCannotConsumeTheRequestedScrollDirection() async {
        let (stream, sink) = AsyncStream<NativePointerActivity.Event>.makeStream()
        var publisher = AgentPointerPublisher(roles: nil)
        _ = publisher.frame(.begin(4, kind: "scroll", key: nil, global: false, button: "left",
                                   count: 1, direction: "up"), now: 0)
        let activity = NativePointerActivity.Operation(sink, generation: 4)
        NativeInputActivity.$stage.withValue(.preparation) {
            activity.posted(.leftMouseDown, at: .zero, window: nil, kind: .click, count: 1)
        }
        let actual = CGPoint(x: 100, y: 112)
        activity.posted(.scrollWheel, at: actual, window: nil, kind: .scroll, count: 1)
        sink.finish()
        var moves = [AgentPointerFrame]()
        for await event in stream {
            if let frame = publisher.frame(event, now: 1) { moves.append(frame) }
        }
        XCTAssertEqual(moves.count, 1)
        XCTAssertEqual(moves.first?.point, actual)
        XCTAssertEqual(moves.first?.direction, "up")
    }

    @MainActor func testUnattendedStreamKeepsTheReleaseAndTheActualOutcome() async throws {
        let (events, sink) = AsyncStream<NativePointerActivity.Event>.makeStream(bufferingPolicy: .bufferingNewest(32))
        let stream = NativePointerActivity(sink)
        let activity = try XCTUnwrap(stream.begin("drag_begin", parameters: [:], global: true))
        for i in 0..<5000 {
            activity.heldEvent(.leftMouseDragged, at: CGPoint(x: i, y: 4))
        }
        activity.ended(at: CGPoint(x: 5000, y: 4), dispatch: "dispatched")
        activity.recordOutcome(success: false)
        activity.finish(success: true)
        stream.shutdown()
        var frames = [AgentPointerFrame]()
        var publisher = AgentPointerPublisher(roles: nil)
        for await event in events {
            if let frame = publisher.frame(event, now: 1) { frames.append(frame) }
        }
        XCTAssertEqual(frames.count, 32)
        XCTAssertEqual(frames.dropLast().last?.kind, .ended)
        XCTAssertEqual(frames.dropLast().last?.point, CGPoint(x: 5000, y: 4))
        XCTAssertEqual(frames.last?.success, false)
    }

    func testDispatchRepositionsObservedElementWithoutRepeatingFeedback() throws {
        var publisher = AgentPointerPublisher(roles: .load(from: folder))
        let node = NativeObservationEncoding.PublishedNode(id: "button", properties: [
            .field(.init(namespace: "macos.ax", name: "AXPosition", capturedValue: .point(60, 200))),
            .field(.init(namespace: "macos.ax", name: "AXSize", capturedValue: .size(80, 24)))
        ])
        _ = publisher.frame(try observation(node), now: 0)
        for action in ["click", "scroll", "insert"] {
                _ = publisher.frame(begin(1, action), now: 1)
            let aim = try XCTUnwrap(publisher.frame(.target(1, node.id, nil), now: 2))
            XCTAssertEqual(aim.point, CGPoint(x: 100, y: 212))
            let actual = CGPoint(x: 100, y: 112)
            let event = NativePointerActivity.Event.posted(
                1, .leftMouseDown, actual, nil, action == "scroll" ? "scroll" : "click", 1)
            let dispatch = publisher.frame(event, now: 3)
            if action == "insert" {
                XCTAssertNil(dispatch, "preparing an editor must not redirect a text cue")
            } else {
                let move = try XCTUnwrap(dispatch)
                XCTAssertEqual(move.point, actual)
                XCTAssertEqual((aim.pulses ?? 0) + (move.pulses ?? 0), action == "click" ? 1 : 0)
                XCTAssertEqual([aim.direction, move.direction].compactMap { $0 }, action == "scroll" ? ["down"] : [])
            }
        }
    }

    func testEditableDocumentAndLostHoldRecovery() throws {
        var publisher = AgentPointerPublisher(roles: .load(from: folder))
        let node = NativeObservationEncoding.PublishedNode(id: "editor", properties: [
            .field(.init(namespace: "macos.ax", name: "AXRole", capturedValue: .string("AXGroup"))),
            .field(.init(namespace: "macos.ax", name: "AXEditable", capturedValue: .boolean(true))),
            .field(.init(namespace: "macos.ax", name: "AXPosition", capturedValue: .point(20, 20))),
            .field(.init(namespace: "macos.ax", name: "AXSize", capturedValue: .size(80, 20)))
        ])
        _ = publisher.frame(try observation(node), now: 0)
        for kind in ["drag_move", "drag_end", "click"] {
            let cue = try XCTUnwrap(publisher.frame(begin(2, kind), now: 1))
            XCTAssertEqual(cue.continuesHold, kind != "click")
        }
        let aim = NativePointerActivity.Event.target(2, node.id, nil)
        XCTAssertEqual(publisher.frame(aim, now: 2)?.role, "text")
    }

    func testStatusFlagsComeOnlyFromExistingObservation() throws {
        var publisher = AgentPointerPublisher(roles: .load(from: folder))
        for (field, value, expected) in [("AXEnabled", false, "not-allowed"), ("AXElementBusy", true, "progress"),
                                         ("AXEnabled", true, "hover")] {
            let node = NativeObservationEncoding.PublishedNode(id: "button", properties: [
                .field(.init(namespace: "macos.ax", name: "AXRole", capturedValue: .string("AXButton"))),
                .field(.init(namespace: "macos.ax", name: field, capturedValue: .boolean(value))),
                .field(.init(namespace: "macos.ax", name: "AXPosition", capturedValue: .point(30, 40))),
                .field(.init(namespace: "macos.ax", name: "AXSize", capturedValue: .size(40, 40)))
            ])
            _ = publisher.frame(begin(3, "click"), now: 0)
            _ = publisher.frame(try observation(node), now: 1)
            let aim = NativePointerActivity.Event.target(3, node.id, nil)
            XCTAssertEqual(publisher.frame(aim, now: 1)?.role, expected)
        }
    }

    @MainActor func testEveryRoleHasDistinctArtworkAndClearMargins() throws {
        let view = AgentPointerAppearance(folder: folder)
        let mapping = try XCTUnwrap(AgentPointerRoles.load(from: folder))
        var artwork = Set<Data>()
        for role in mapping.glyphs.keys {
            view.show(role)
            let contents = try XCTUnwrap(view.layer.sublayers?.last?.contents)
            let bitmap = contents as! CGImage
            let ctx = try XCTUnwrap(CGContext(data: nil, width: 112, height: 112, bitsPerComponent: 8,
                bytesPerRow: 448, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
            ctx.draw(bitmap, in: CGRect(x: 0, y: 0, width: 112, height: 112))
            let rgba = try XCTUnwrap(ctx.data).assumingMemoryBound(to: UInt8.self)
            let pixels = Data(bytes: rgba, count: 112 * 448)
            XCTAssertTrue(artwork.insert(pixels).inserted, role)
            XCTAssertLessThanOrEqual(rgba[56 * 448 + 16 * 4 + 3], 3, role)
            XCTAssertGreaterThan(stride(from: 3, to: pixels.count, by: 4).filter { pixels[$0] > 180 }.count, 100, role)
        }
    }

    func testArrowHasClearMarginsAtBothDisplayScales() throws {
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
            XCTAssertLessThanOrEqual(alpha(11, 25), 3)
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
