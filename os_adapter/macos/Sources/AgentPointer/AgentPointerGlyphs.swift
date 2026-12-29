// Core Graphics artwork for the 56-unit role grid used by roles.json.
// Render once per requested glyph. Anchoring and motion belong to the display.
import CoreGraphics
import Foundation

struct AgentPointerGlyphs {
    private typealias Style = AgentPointerAssets
    private let c: CGContext
    private let white = CGColor(gray: 1, alpha: 1)
    private let ink = color(0x314D60)
    private let rim = color(0xF4FCFF)

    static func image(role: String, tip: CGPoint) -> CGImage? {
        let size = 224
        guard
            let c = CGContext(
                data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: 0,
                space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
        else { return nil }
        c.translateBy(x: 0, y: CGFloat(size))
        c.scaleBy(x: 4, y: -4)
        c.setLineJoin(.round)
        c.setLineCap(.round)
        guard AgentPointerGlyphs(c: c).draw(role, tip: tip) else { return nil }
        return c.makeImage()
    }

    private static func color(_ hex: UInt32, _ alpha: CGFloat = 1) -> CGColor {
        CGColor(
            srgbRed: CGFloat(hex >> 16) / 255, green: CGFloat((hex >> 8) & 255) / 255, blue: CGFloat(hex & 255) / 255,
            alpha: alpha)
    }

    private func path(_ xy: [CGFloat], close: Bool = true) -> CGPath {
        let p = CGMutablePath()
        p.move(to: CGPoint(x: xy[0], y: xy[1]))
        for i in stride(from: 2, to: xy.count, by: 2) { p.addLine(to: CGPoint(x: xy[i], y: xy[i + 1])) }
        if close { p.closeSubpath() }
        return p
    }

    private func circle(_ x: CGFloat, _ y: CGFloat, _ r: CGFloat) -> CGPath {
        CGPath(ellipseIn: CGRect(x: x - r, y: y - r, width: 2 * r, height: 2 * r), transform: nil)
    }

    private func line(_ p: CGPath, _ color: CGColor, _ weight: CGFloat) {
        c.addPath(p)
        c.setStrokeColor(color)
        c.setLineWidth(weight)
        c.strokePath()
    }

    private func stroke(_ xy: [CGFloat], _ color: CGColor, _ weight: CGFloat) {
        line(path(xy, close: false), color, weight)
    }

    private func pearl(
        _ p: CGPath, _ colors: [UInt32] = [0xFFFFFF, 0xEFF8FC, 0xDCEFF4, 0x98C6D1, 0xE2F9F3], width: CGFloat = 0.97
    ) {
        let bounds = p.boundingBoxOfPath
        let shades = colors.map { Self.color($0) }
        let gradient = CGGradient(
            colorsSpace: CGColorSpace(name: CGColorSpace.sRGB)!, colors: shades as CFArray,
            locations: colors.count == 5 ? [0, 0.3, 0.61, 0.625, 1] : nil)!
        c.saveGState()
        c.setShadow(offset: CGSize(width: 0.2, height: -2.8), blur: 4, color: Self.color(0x152F47, 0.26))
        line(p, rim, width + 1.05)
        c.restoreGState()
        c.saveGState()
        c.addPath(p)
        c.clip()
        c.drawLinearGradient(
            gradient, start: CGPoint(x: bounds.midX - bounds.width * 0.22, y: bounds.minY),
            end: CGPoint(x: bounds.midX + bounds.width * 0.22, y: bounds.maxY),
            options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
        line(p, Self.color(0xFFFFFF, 0.62), width + 0.86)
        c.restoreGState()
        line(p, ink, width)
    }

    private func beam(_ xy: [CGFloat], width: CGFloat = 2) {
        let p = path(xy, close: false)
        line(p, rim, width + 2.35)
        line(p, ink, width + 0.9)
        line(p, Self.color(0xCBEBEE), width - 0.65)
    }

    private func arrow(tip: CGPoint) {
        c.saveGState()
        let ratio = 56 / Style.size.width
        c.translateBy(x: tip.x - Style.hotspot.x * ratio, y: tip.y + (Style.size.height - Style.hotspot.y) * ratio)
        c.scaleBy(x: ratio, y: -ratio)
        Style.draw(in: c)
        c.restoreGState()
    }

    private func badge(_ role: String) {
        c.saveGState()
        defer { c.restoreGState() }
        c.translateBy(x: 38.1, y: 38.1)
        if role == "progress" {
            spinner(5.15)
            return
        }
        let disk = circle(0, 0, 5.55)
        let blue: [UInt32] = [0x6D96A8, 0x355F74, 0x24465F]
        let green: [UInt32] = [0x76B3B2, 0x427D80, 0x2B5E67]
        let rose: [UInt32] = [0xC5808A, 0xA65066, 0x813B58]
        if role == "pin" {
            let pin = CGMutablePath()
            pin.move(to: .init(x: 0, y: 6.5))
            pin.addCurve(to: .init(x: -5.2, y: -1.5), control1: .init(x: -1.5, y: 4.5), control2: .init(x: -5.2, y: 1))
            pin.addArc(center: .init(x: 0, y: -1.5), radius: 5.2, startAngle: .pi, endAngle: 2 * .pi, clockwise: false)
            pin.addCurve(to: .init(x: 0, y: 6.5), control1: .init(x: 5.2, y: 1), control2: .init(x: 1.5, y: 4.5))
            pin.closeSubpath()
            pearl(pin, blue, width: 0.66)
            line(circle(0, -1.5, 1.6), white, 1.3)
            return
        }
        pearl(disk, role == "copy" ? green : role == "no-drop" ? rose : blue, width: 0.65)
        switch role {
        case "copy", "no-drop":
            stroke([-2.6, 0, 2.6, 0], white, 1.42)
            if role == "copy" { stroke([0, -2.6, 0, 2.6], white, 1.42) }
        case "context-menu": for i: CGFloat in [-2.15, 0, 2.15] { stroke([-2.45, i, 2.45, i], white, 1.05) }
        case "alias":
            stroke([-2, 2, 2, -2, -1.25, -2], white, 1.34)
            stroke([2, -2, 2, 1.25], white, 1.34)
        case "person":
            c.setFillColor(white)
            c.fillEllipse(in: CGRect(x: -1.6, y: -3.4, width: 3.2, height: 3.2))
            let p = CGMutablePath()
            p.move(to: .init(x: -2.8, y: 2.55))
            p.addQuadCurve(to: .init(x: 2.8, y: 2.55), control: .init(x: 0, y: -0.75))
            line(p, white, 1.35)
        default:
            let q = CGMutablePath()
            q.move(to: .init(x: -1.9, y: -1.65))
            q.addCurve(
                to: .init(x: 1.85, y: -1.62), control1: .init(x: -1.6, y: -3.85), control2: .init(x: 1.85, y: -3.6))
            q.addCurve(to: .init(x: 0, y: 0.9), control1: .init(x: 1.85, y: -0.2), control2: .init(x: 0, y: -0.36))
            line(q, white, 1.27)
            stroke([0, 2.8, 0, 2.9], white, 1.55)
        }
    }

    private func spinner(_ r: CGFloat) {
        let ring = circle(0, 0, r)
        let width = r * 0.28
        line(ring, rim, width + 1.8)
        line(ring, ink, width + 0.72)
        line(ring, Self.color(0xDAF2F3), width)
        let progress = CGMutablePath()
        progress.addArc(center: .zero, radius: r, startAngle: -.pi / 2, endAngle: 0.42, clockwise: false)
        line(progress, Self.color(0x47788B), width)
    }

    private func hand(_ role: String) {
        let p = CGMutablePath()
        func to(_ x: CGFloat, _ y: CGFloat) { p.addLine(to: .init(x: x, y: y)) }
        func curve(_ x: CGFloat, _ y: CGFloat, _ u: CGFloat, _ v: CGFloat, _ endX: CGFloat, _ endY: CGFloat) {
            p.addCurve(to: .init(x: endX, y: endY), control1: .init(x: x, y: y), control2: .init(x: u, y: v))
        }
        p.move(to: .init(x: 24, y: 39))
        to(24, 37.1)
        curve(22.1, 35.3, 19.8, 31.9, 17.9, 29.1)
        curve(16.7, 27, 19.1, 25.6, 20.7, 26.9)
        to(23.4, 29.1)
        switch role {
        case "link":
            to(23.8, 18.1)
            curve(23.9, 15.4, 27.6, 15.3, 27.65, 18.1)
            to(27.65, 26.1)
            curve(27.65, 22.9, 31.3, 22.9, 31.3, 25.7)
            to(31.3, 26.6)
            curve(31.3, 23.7, 34.95, 24, 34.95, 26.9)
            to(34.95, 27.8)
            curve(35.3, 25, 38.35, 25.5, 38.35, 28.1)
        case "grab":
            to(20, 21.8)
            curve(18.9, 19.3, 22.2, 18.1, 23.4, 20.5)
            to(26.2, 26.1)
            to(25.45, 18.3)
            curve(25.2, 15.7, 29, 15.5, 29.15, 18.1)
            to(29.8, 25.35)
            to(31.1, 19.2)
            curve(31.6, 16.8, 35.1, 17.3, 34.65, 20.1)
            to(33.65, 26.7)
            to(36, 22.65)
            curve(37.3, 20.5, 40.1, 22.1, 39.1, 24.4)
            to(38.35, 28.1)
        default:
            to(23.35, 24.45)
            curve(23.35, 21.7, 27.15, 21.7, 27.15, 24.45)
            to(27.15, 26.4)
            to(27.15, 23.3)
            curve(27.15, 20.5, 31, 20.5, 31, 23.3)
            to(31, 26.1)
            to(31, 23.9)
            curve(31, 21.3, 34.7, 21.6, 34.7, 24.2)
            to(34.7, 26.8)
            to(34.7, 25.4)
            curve(34.8, 22.9, 38.35, 23.65, 38.35, 26.65)
        }
        curve(38.45, 33.5, 37.7, 34.55, 35.65, 37.15)
        to(35.65, 39)
        p.closeSubpath()
        if role == "grabbing" { c.translateBy(x: 0, y: -2.15) }
        pearl(p, width: 1.02)
        stroke([25.5, 36.7, 34.2, 36.7], Self.color(0xFFFFFF, 0.8), 0.7)
    }

    private func resize(_ role: String) {
        c.translateBy(x: 28, y: 28)
        if role == "row-resize" || role == "ns-resize" { c.rotate(by: .pi / 2) }
        if role == "nwse-resize" { c.rotate(by: .pi / 4) }
        if role == "nesw-resize" { c.rotate(by: -.pi / 4) }
        if role == "col-resize" || role == "row-resize" {
            for _ in 0..<2 {
                beam([-1.85, -8.9, -1.85, 8.9], width: 1.65)
                pearl(path([-13.1, 0, -8.1, -4.4, -8.1, -1.4, -5, -1.4, -5, 1.4, -8.1, 1.4, -8.1, 4.4]))
                c.rotate(by: .pi)
            }
        } else {
            pearl(path([-12.8, 0, -7, -5.3, -7, -1.75, 7, -1.75, 7, -5.3, 12.8, 0, 7, 5.3, 7, 1.75, -7, 1.75, -7, 5.3]))
        }
    }

    private func draw(_ role: String, tip: CGPoint) -> Bool {
        if ["hover", "copy", "alias", "help", "no-drop", "person", "pin", "context-menu", "progress", "drop"].contains(
            role)
        {
            if role == "drop" {
                for r: CGFloat in [6, 10] {
                    line(circle(tip.x, tip.y, r), rim, 2.1)
                    line(circle(tip.x, tip.y, r), Style.rippleColor, 1.05)
                }
            }
            arrow(tip: tip)
            if role != "hover" && role != "drop" { badge(role) }
            return true
        }
        // The pointer tip is the pivot, including the off-centre pen and lens.
        c.translateBy(x: tip.x, y: tip.y)
        c.scaleBy(x: 0.91, y: 0.91)
        c.translateBy(x: -tip.x, y: -tip.y)
        switch role {
        case "wait":
            c.translateBy(x: tip.x, y: tip.y)
            spinner(8.85)
        case "not-allowed":
            let ring = circle(tip.x, tip.y, 9.5)
            let bar = path([21.6, 21.6, 34.4, 34.4], close: false)
            for (shade, w) in [(rim, 5.25), (Self.color(0x683D52), 3.7), (Self.color(0xC36F80), 2.25)] {
                line(ring, shade, w)
                line(bar, shade, w)
            }
        case "link", "grab", "grabbing": hand(role)
        case "text", "vertical-text":
            c.translateBy(x: 28, y: 28)
            if role == "vertical-text" { c.rotate(by: .pi / 2) }
            pearl(
                path([
                    -4.55, -11, -1.6, -11, 0, -10, 1.6, -11, 4.55, -11, 4.55, -9.4, 1.1, -8.4, 1.1, 8.4, 4.55, 9.4,
                    4.55, 11, 1.6, 11, 0, 10, -1.6, 11, -4.55, 11, -4.55, 9.4, -1.1, 8.4, -1.1, -8.4, -4.55, -9.4
                ]), width: 1)
        case "crosshair":
            c.translateBy(x: 28, y: 28)
            for _ in 0..<4 {
                beam([0, -11.5, 0, -4], width: 1.8)
                c.rotate(by: .pi / 2)
            }
            pearl(circle(0, 0, 1.2), width: 0.9)
        case "cell":
            pearl(
                path([26, 17, 30, 17, 30, 26, 39, 26, 39, 30, 30, 30, 30, 39, 26, 39, 26, 30, 17, 30, 17, 26, 26, 26]))
        case "pen":
            pearl(path([18, 38, 19.2, 31.85, 34.9, 16.15, 39.85, 21.1, 24.15, 36.8]))
            stroke([19.4, 32, 24, 36.6], ink, 1.1)
            stroke([32.2, 19, 37, 23.8], ink, 1.25)
            stroke([22.6, 33.4, 33.6, 22.4], Self.color(0x5F8798), 1.3)
        case "zoom-in", "zoom-out":
            beam([30, 30, 39.3, 39.3], width: 3.3)
            pearl(circle(25, 25, 9.35), width: 1.3)
            stroke([20.9, 25, 29.1, 25], ink, 1.85)
            if role == "zoom-in" { stroke([25, 20.9, 25, 29.1], ink, 1.85) }
        case "move", "all-scroll":
            c.translateBy(x: 28, y: 28)
            var points = [CGFloat]()
            for arm in 0..<4 {
                let turn = CGAffineTransform(rotationAngle: CGFloat(arm) * .pi / 2)
                for (x, y): (CGFloat, CGFloat) in [
                    (-1.8, -6.75), (-4.7, -6.75), (0, -12), (4.7, -6.75), (1.8, -6.75), (1.8, -1.8)
                ] {
                    let p = CGPoint(x: x, y: y).applying(turn)
                    points += [p.x, p.y]
                }
            }
            pearl(path(points))
            if role == "all-scroll" { pearl(circle(0, 0, 2.85), width: 1.1) }
        case "col-resize", "row-resize", "ew-resize", "ns-resize", "nwse-resize", "nesw-resize": resize(role)
        default: return false
        }
        return true
    }
}
