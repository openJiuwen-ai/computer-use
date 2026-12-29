// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import QuartzCore

/// Rasterized by Core Animation at the current screen scale from generated SVG
/// drawing commands. The artwork remains independent of motion and input.
private final class AgentPointerArtworkLayer: CALayer {
    override func draw(in context: CGContext) { AgentPointerAssets.draw(in: context) }
}

/// Reusable visual component. Needs only AppKit/QuartzCore and generated assets;
/// knows nothing about apps, windows, accessibility, input or desktop policy.
@MainActor final class AgentPointerAppearance {
    enum State { case active, idle, pressed, holding, dragging }
    private typealias Style = AgentPointerAssets
    let layer = CALayer()
    private let entrance = CALayer()
    private let glyph = CALayer()
    private let symbol = CALayer()
    private let roles: AgentPointerRoles?
    private var images = [String: CGImage]()
    private(set) var visibleRole: String?
    private let body = AgentPointerArtworkLayer()
    private let flash = CAShapeLayer()
    private let ring = CAShapeLayer()
    private let repeatRing = CAShapeLayer()
    private let down = CAShapeLayer()
    private let held = CAShapeLayer()
    private let accent = CAShapeLayer()
    private var state = State.active
    private var movementEndsAt: CFTimeInterval = 0
    private var dragging = false
    private var reducedMotion = false

    init(folder: URL? = AgentPointerRoles.folder) {
        roles = .load(from: folder)
        // Motion layers keep their origin at the hotspot. Only the artwork has
        // finite bounds, positioned so its SVG origin shares the same hotspot.
        for value in [layer, entrance, glyph, body, flash, ring, repeatRing, down, held, accent] {
            value.anchorPoint = .zero
            value.actions = ["opacity": NSNull(), "path": NSNull(), "strokeColor": NSNull()]
        }
        layer.setAffineTransform(CGAffineTransform(scaleX: Style.displayScale, y: Style.displayScale))
        body.bounds = CGRect(origin: .zero, size: Style.size)
        body.position = CGPoint(x: -Style.hotspot.x, y: Style.hotspot.y - Style.size.height)
        body.needsDisplayOnBoundsChange = true
        body.setNeedsDisplay()
        flash.path = Style.path()
        flash.fillColor = Style.reducedMotionPressedColor
        flash.opacity = 0
        for shape in [ring, repeatRing, down, held, accent] {
            shape.strokeColor = Style.rippleColor
            shape.fillColor = nil
            shape.lineWidth = Style.rippleWidth
            shape.opacity = 0
            shape.shadowColor = CGColor(srgbRed: 0.89, green: 0.97, blue: 1, alpha: 1)
            shape.shadowOffset = .zero
            shape.shadowRadius = 0.6
            shape.shadowOpacity = 0.86
        }
        ring.path = Self.circle(Style.rippleToRadius)
        repeatRing.path = ring.path
        down.path = Self.circle(Style.feedbackRingRadius)
        held.path = Self.circle(Style.feedbackRingRadius + 2)
        accent.lineCap = .round
        accent.lineJoin = .round
        accent.strokeColor = CGColor(srgbRed: 0.24, green: 0.41, blue: 0.5, alpha: 1)
        accent.lineWidth = 1.22
        glyph.addSublayer(body)
        glyph.addSublayer(flash)
        entrance.addSublayer(ring)
        entrance.addSublayer(glyph)
        for shape in [repeatRing, down, held] { entrance.insertSublayer(shape, below: glyph) }
        entrance.addSublayer(accent)
        layer.addSublayer(entrance)
        symbol.isHidden = true
        symbol.minificationFilter = .trilinear
        layer.addSublayer(symbol)
    }

    func show(_ role: String?) {
        guard role != visibleRole else { return }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        defer { CATransaction.commit() }
        symbol.removeAnimation(forKey: "spin")
        visibleRole = nil
        symbol.isHidden = true
        entrance.isHidden = false
        guard let role, let tip = roles?.glyphs[role], tip.count == 2 else { return }
        if images[role] == nil {
            images[role] = AgentPointerGlyphs.image(role: role, tip: CGPoint(x: tip[0], y: tip[1]))
        }
        guard let image = images[role] else { return }
        symbol.contents = image
        symbol.bounds = CGRect(origin: .zero, size: Style.size)
        symbol.position = CGPoint(x: (28 - tip[0]) * Style.size.width / 56, y: (tip[1] - 28) * Style.size.height / 56)
        symbol.isHidden = false
        entrance.isHidden = true
        visibleRole = role
        if role == "wait" && !reducedMotion {
            let spin = CABasicAnimation(keyPath: "transform.rotation.z")
            spin.byValue = -2 * Double.pi
            spin.duration = 1.2
            spin.repeatCount = .infinity
            symbol.add(spin, forKey: "spin")
        }
    }

    /// Directed AX actions leave the user's physical pointer alone. A ripple
    /// can mark the target without introducing another arrow or I-beam.
    func showPointer(_ enabled: Bool, role: String?) {
        show(enabled && role != "hover" ? role : nil)
        glyph.isHidden = !enabled
    }

    func orientArrow(_ transform: CGAffineTransform) {
        guard body.affineTransform() != transform else { return }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        body.position = CGPoint(x: -Style.hotspot.x, y: Style.hotspot.y - Style.size.height).applying(transform)
        body.setAffineTransform(transform)
        flash.setAffineTransform(transform)
        CATransaction.commit()
    }

    func setReducedMotion(_ value: Bool) {
        guard reducedMotion != value else { return }
        reducedMotion = value
        if visibleRole == "wait" {
            show(nil)
            show("wait")
        }
        cancelFeedback()
        layer.removeAnimation(forKey: "move")
        movementEndsAt = 0
        setDragging(state == .dragging)
    }

    func setState(_ state: State) {
        guard self.state != state else { return }
        self.state = state
        down.opacity = [.pressed, .holding, .dragging].contains(state) ? 1 : 0
        held.opacity = state == .holding ? 0.65 : 0
        accent.removeAnimation(forKey: "feedback")
        accent.opacity = state == .dragging ? 1 : 0
        if state == .dragging { accent.path = Self.mark("drag") }
        setDragging(state == .dragging)
        setOpacity(state == .idle ? Float(Style.idleOpacity) : 1)
    }

    private func setOpacity(_ value: Float) {
        guard layer.opacity != value else { return }
        let from = layer.presentation()?.opacity ?? layer.opacity
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        layer.opacity = value
        let animation = CABasicAnimation(keyPath: "opacity")
        animation.fromValue = from
        animation.toValue = value
        animation.duration = value < from ? Style.idleFade : Style.idleWake
        animation.timingFunction = Self.easing()
        layer.add(animation, forKey: "idle")
        CATransaction.commit()
    }

    /// Host chooses whether a move should animate and whether to fade in.
    func moveTo(_ position: CGPoint, animated: Bool = true, appear: Bool = false, scale: CGFloat = 1) {
        let now = CACurrentMediaTime()
        let from = layer.presentation()?.position ?? layer.position
        let changed = layer.position != position
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        let rasterScale = scale * Style.displayScale
        if body.contentsScale != rasterScale { body.setNeedsDisplay() }
        for value in [layer, entrance, glyph, body, flash, ring, repeatRing, down, held, accent] {
            value.contentsScale = rasterScale
        }
        layer.isHidden = false
        layer.position = position
        if !animated || appear || reducedMotion {
            layer.removeAnimation(forKey: "move")
            movementEndsAt = now
        } else if changed {
            // Replace movement rather than queuing old path segments. Feedback
            // is cancelled at operation boundaries, not at every drag point.
            let animation = CABasicAnimation(keyPath: "position")
            animation.fromValue = NSValue(point: from)
            animation.toValue = NSValue(point: position)
            animation.duration = Self.duration(from: from, to: position, dragging: dragging)
            animation.timingFunction = Self.easing()
            layer.add(animation, forKey: "move")
            movementEndsAt = now + animation.duration
        }
        if appear {
            cancelFeedback()
            let appearance = CABasicAnimation(keyPath: "opacity")
            appearance.fromValue = 0
            appearance.toValue = 1
            appearance.duration = Style.appear
            entrance.add(appearance, forKey: "appear")
        }
        CATransaction.commit()
    }

    private func setDragging(_ value: Bool) {
        dragging = value
        let pressed = state == .pressed || state == .holding
        let scale: CGFloat = reducedMotion ? 1 : value ? Style.dragScale : pressed ? Style.pressScales[1] : 1
        let current = glyph.value(forKeyPath: "transform.scale") as? CGFloat ?? 1
        guard current != scale else { return }
        let from = glyph.presentation()?.value(forKeyPath: "transform.scale") ?? current
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        glyph.setValue(scale, forKeyPath: "transform.scale")
        let animation = CABasicAnimation(keyPath: "transform.scale")
        animation.fromValue = from
        animation.toValue = scale
        animation.duration = reducedMotion ? 0 : Style.dragTransition
        glyph.add(animation, forKey: "hold")
        CATransaction.commit()
    }

    func click(count: Int = 1, button: String = "left") {
        cancelFeedback()
        let delay = max(0, movementEndsAt - CACurrentMediaTime())
        if reducedMotion {
            let animation = CAKeyframeAnimation(keyPath: "opacity")
            animation.values = [1, 1, 0]
            animation.keyTimes = [0, NSNumber(value: Style.reducedMotionHoldUntil), 1]
            animation.duration = Style.reducedMotionFlash
            flash.add(animation, forKey: "feedback")
            return
        }
        let ripple = CAAnimationGroup()
        let expansion = CABasicAnimation(keyPath: "path")
        expansion.fromValue = Self.circle(Style.rippleFromRadius)
        expansion.toValue = Self.circle(Style.rippleToRadius)
        expansion.duration = Style.rippleDuration
        let fade = CABasicAnimation(keyPath: "opacity")
        fade.fromValue = Style.rippleFromOpacity
        fade.toValue = 0
        fade.duration = Style.rippleDuration
        ripple.animations = [expansion, fade]
        ripple.duration = Style.rippleDuration
        let start = CACurrentMediaTime() + delay
        ripple.beginTime = start
        ring.strokeColor = button == "right" ? Style.feedbackSecondaryColor : Style.rippleColor
        ring.add(ripple, forKey: "feedback")
        if count > 1 {
            repeatRing.strokeColor = ring.strokeColor
            ripple.beginTime += Style.pressDoubleDuration / 2
            repeatRing.add(ripple, forKey: "feedback")
        }
        if button == "middle" { indicate("middle") }
        if !dragging && count > 0 {
            let press = CAKeyframeAnimation(keyPath: "transform.scale")
            press.values = count > 1 ? Style.pressDoubleScales : Style.pressScales
            press.keyTimes = (count > 1 ? Style.pressDoubleTimes : Style.pressTimes).map { NSNumber(value: $0) }
            press.duration = count > 1 ? Style.pressDoubleDuration : Style.pressDuration
            press.beginTime = start
            glyph.add(press, forKey: "feedback")
        }
    }

    func cancelFeedback() {
        ring.removeAllAnimations()
        repeatRing.removeAllAnimations()
        accent.removeAllAnimations()
        glyph.removeAnimation(forKey: "feedback")
        flash.removeAllAnimations()
    }

    func hide() {
        layer.isHidden = true
        cancelFeedback()
        layer.removeAnimation(forKey: "move")
        movementEndsAt = 0
    }

    func stop() {
        cancelFeedback()
        for value in [layer, entrance, glyph, body, flash, ring] { value.removeAllAnimations() }
        layer.removeFromSuperlayer()
    }

    private static func circle(_ radius: CGFloat) -> CGPath {
        CGPath(ellipseIn: CGRect(x: -radius, y: -radius, width: radius * 2, height: radius * 2), transform: nil)
    }

    func indicate(_ direction: String) {
        guard !dragging else { return }
        accent.path = Self.mark(direction)
        let cue = CAKeyframeAnimation(keyPath: "opacity")
        cue.values = [1, 1, 0]
        cue.keyTimes = [0, 0.75, 1]
        cue.duration = Style.feedbackScroll
        cue.beginTime = max(CACurrentMediaTime(), movementEndsAt)
        accent.add(cue, forKey: "feedback")
    }

    private static func mark(_ kind: String) -> CGPath {
        let path = CGMutablePath()
        if kind == "drag" {
            for offset in [-3, 0, 3] {
                path.move(to: CGPoint(x: 12 + offset, y: -12 + offset))
                path.addLine(to: CGPoint(x: 14 + offset, y: -14 + offset))
            }
        } else if kind == "middle" {
            path.addRoundedRect(in: CGRect(x: 10, y: -17, width: 3, height: 6), cornerWidth: 1.5, cornerHeight: 1.5)
        } else {
            let dx: CGFloat = kind == "left" ? -1 : kind == "right" ? 1 : 0
            let dy: CGFloat = kind == "up" ? 1 : kind == "down" ? -1 : 0
            for step: CGFloat in [-1.25, 1.75] {
                let x = 14 + dx * step, y = -14 + dy * step
                path.move(to: CGPoint(x: x - dy * 2.25, y: y + dx * 2.25))
                path.addLine(to: CGPoint(x: x + dx * 2.25, y: y + dy * 2.25))
                path.addLine(to: CGPoint(x: x + dy * 2.25, y: y - dx * 2.25))
            }
        }
        return path
    }

    nonisolated static func duration(from: CGPoint, to: CGPoint, dragging: Bool = false) -> Double {
        let distance = hypot(to.x - from.x, to.y - from.y)
        return dragging
            ? min(Style.dragMax, max(Style.dragMin, distance / Style.dragPointsPerSecond))
            : min(Style.moveMax, max(Style.moveMin, distance / Style.movePointsPerSecond))
    }

    private static func easing() -> CAMediaTimingFunction {
        let e = Style.easing
        return CAMediaTimingFunction(controlPoints: e[0], e[1], e[2], e[3])
    }
}
