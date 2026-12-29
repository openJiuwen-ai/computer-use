// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import CoreGraphics

/// Display-only arithmetic. Coordinates are Quartz screen points until the
/// final AppKit conversion; image pixels and Retina scale never enter here.
enum AgentPointerGeometry {
    static func valid(_ rect: CGRect) -> Bool {
        [rect.minX, rect.minY, rect.width, rect.height].allSatisfy(\.isFinite) && rect.width > 0 && rect.height > 0
    }

    static func appKit(_ rect: CGRect, primaryHeight: CGFloat) -> CGRect {
        CGRect(x: rect.minX, y: primaryHeight - rect.maxY, width: rect.width, height: rect.height)
    }

    /// Give the halo, off-centre role glyphs and click rings space on all
    /// sides. Only the transparent canvas grows, never the input rectangle.
    static func canvas(_ window: CGRect) -> CGRect {
        let side = max(AgentPointerAssets.size.width, AgentPointerAssets.size.height)
        let pad = ceil(side * AgentPointerAssets.displayScale)
        return window.insetBy(dx: -pad, dy: -pad)
    }

    /// Turn the arrow inward only at a physical desktop edge, not at a
    /// window boundary or a seam with another display. AppKit axes, y up.
    static func orientation(at tip: CGPoint, screens: [CGRect]) -> CGAffineTransform {
        let span = ceil(AgentPointerAssets.displayScale * (AgentPointerAssets.path().boundingBoxOfPath.width
            + AgentPointerAssets.outlineWidth))
        let right = CGPoint(x: tip.x + span, y: tip.y)
        let below = CGPoint(x: tip.x, y: tip.y - span)
        let inside: (CGPoint) -> Bool = { p in
            screens.contains { p.x >= $0.minX && p.x <= $0.maxX && p.y >= $0.minY && p.y <= $0.maxY }
        }
        return CGAffineTransform(scaleX: inside(right) ? 1 : -1, y: inside(below) ? 1 : -1)
    }

    /// Keep the interaction hotspot at its original window-local position.
    /// This position is decoration, never a coordinate mapping for input.
    static func restingPoint(offset: CGPoint, in frame: CGRect) -> CGPoint {
        CGPoint(x: frame.minX + offset.x, y: frame.minY + offset.y)
    }

}
