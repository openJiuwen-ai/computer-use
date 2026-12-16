// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import QuartzCore
import XCTest

@testable import ComputerUseDriver

final class AgentPointerTests: XCTestCase {
    private var folder: URL {
        URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("assets/agent-pointer")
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
        XCTAssertNil(publisher.frame(.index(.init(nodes: [node])), now: 0))
        let begin = AgentPointerFrame(kind: .begin, generation: 1)
        for intent in ["insert", "replace", "paste"] {
            let cue = publisher.frame(.begin(begin, intent: intent, shortcut: nil), now: 1)
            XCTAssertEqual(cue?.role, "text")
        }
        let shortcut = publisher.frame(.begin(begin, intent: "key", shortcut: "super+c"), now: 2)
        XCTAssertEqual(shortcut?.role, "copy")
        _ = publisher.frame(.begin(begin, intent: "click", shortcut: nil), now: 3)
        let aim = AgentPointerNotice.aim(.init(kind: .aim, generation: 1), reference: node.id)
        let cue = try XCTUnwrap(publisher.frame(aim, now: 3))
        XCTAssertEqual(cue.point, CGPoint(x: 100, y: 65))
        XCTAssertEqual(cue.role, "text")
        let payload = String(decoding: try JSONEncoder().encode(cue), as: UTF8.self)
        XCTAssertFalse(payload.contains("secret") || payload.contains("private-reference"))
        XCTAssertNil(publisher.frame(.frame(.init(kind: .move, generation: 1)), now: 4))
        _ = publisher.frame(.begin(begin, intent: "click", shortcut: nil), now: 31)
        XCTAssertNil(publisher.frame(aim, now: 31)?.point)
        XCTAssertNotNil(publisher.frame(.frame(.init(kind: .move, generation: 1)), now: 31))
    }

    @MainActor func testPreparationCannotConsumeTheRequestedScrollDirection() async {
        let (stream, sink) = AsyncStream<AgentPointerNotice>.makeStream()
        let activity = AgentPointer.Activity(sink, generation: 4, direction: "up")
        NativeInputActivity.$stage.withValue(.preparation) {
            activity.move(to: .zero, window: nil)
        }
        let actual = CGPoint(x: 100, y: 112)
        activity.move(to: actual, window: nil)
        sink.finish()
        var moves = [AgentPointerFrame]()
        for await event in stream {
            if case .frame(let frame) = event { moves.append(frame) }
        }
        XCTAssertEqual(moves.count, 1)
        XCTAssertEqual(moves.first?.point, actual)
        XCTAssertEqual(moves.first?.direction, "up")
    }

    func testDispatchRepositionsObservedElementWithoutRepeatingFeedback() throws {
        var publisher = AgentPointerPublisher(roles: .load(from: folder))
        let node = NativeObservationEncoding.PublishedNode(id: "button", properties: [
            .field(.init(namespace: "macos.ax", name: "AXPosition", capturedValue: .point(60, 200))),
            .field(.init(namespace: "macos.ax", name: "AXSize", capturedValue: .size(80, 24)))
        ])
        _ = publisher.frame(.index(.init(nodes: [node])), now: 0)
        for action in ["click", "scroll", "insert"] {
            let begin = AgentPointerFrame(kind: .begin, generation: 1)
            _ = publisher.frame(.begin(begin, intent: action, shortcut: nil), now: 1)
            let hint = AgentPointerFrame(kind: .aim, generation: 1, pulses: action == "click" ? 1 : 0,
                                         direction: action == "scroll" ? "down" : nil)
            let aim = try XCTUnwrap(publisher.frame(.aim(hint, reference: node.id), now: 2))
            XCTAssertEqual(aim.point, CGPoint(x: 100, y: 212))
            let actual = AgentPointerFrame(kind: .move, generation: 1, point: CGPoint(x: 100, y: 112),
                                           pulses: action == "scroll" ? 0 : 1, direction: hint.direction)
            let dispatch = publisher.frame(.frame(actual), now: 3)
            if action == "insert" {
                XCTAssertNil(dispatch, "preparing an editor must not redirect a text cue")
            } else {
                let move = try XCTUnwrap(dispatch)
                XCTAssertEqual(move.point, actual.point)
                XCTAssertEqual((aim.pulses ?? 0) + (move.pulses ?? 0), hint.pulses)
                XCTAssertEqual([aim.direction, move.direction].compactMap { $0 }, [hint.direction].compactMap { $0 })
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
        _ = publisher.frame(.index(.init(nodes: [node])), now: 0)
        let begin = AgentPointerFrame(kind: .begin, generation: 2)
        for kind in ["drag_move", "drag_end", "click"] {
            let cue = try XCTUnwrap(publisher.frame(.begin(begin, intent: kind, shortcut: nil), now: 1))
            XCTAssertEqual(cue.continuesHold, kind != "click")
        }
        let aim = AgentPointerNotice.aim(.init(kind: .aim, generation: 2), reference: node.id)
        XCTAssertEqual(publisher.frame(aim, now: 2)?.role, "text")
    }

    func testStatusFlagsComeOnlyFromExistingObservation() throws {
        var publisher = AgentPointerPublisher(roles: .load(from: folder))
        let begin = AgentPointerFrame(kind: .begin, generation: 3)
        _ = publisher.frame(.begin(begin, intent: "click", shortcut: nil), now: 0)
        for (field, value, expected) in [("AXEnabled", false, "not-allowed"), ("AXElementBusy", true, "progress"),
                                         ("AXEnabled", true, "hover")] {
            let node = NativeObservationEncoding.PublishedNode(id: "button", properties: [
                .field(.init(namespace: "macos.ax", name: "AXRole", capturedValue: .string("AXButton"))),
                .field(.init(namespace: "macos.ax", name: field, capturedValue: .boolean(value))),
                .field(.init(namespace: "macos.ax", name: "AXPosition", capturedValue: .point(30, 40))),
                .field(.init(namespace: "macos.ax", name: "AXSize", capturedValue: .size(40, 40)))
            ])
            _ = publisher.frame(.index(.init(nodes: [node])), now: 1)
            let aim = AgentPointerNotice.aim(.init(kind: .aim, generation: 3), reference: node.id)
            XCTAssertEqual(publisher.frame(aim, now: 1)?.role, expected)
        }
    }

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
