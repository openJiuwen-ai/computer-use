// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

/// One original element and its known clipping ancestors. A table bounds its
/// direct rows; ordinary wrapper frames do not clip. A scroll region can
/// prepare the original element for a click.
@MainActor struct NativeElementViewport {
    struct Exposure {
        let mapping: WindowGeometry.WindowMapping
        let region: AXUIElement
        let viewport: CGRect
        let frame: CGRect
        let direction: String
        let pages: Double
        let distance: Double
        var inputPoint: CGPoint? = nil
        var receiverBounds: CGRect? = nil
        var probe = false
        var point: CGPoint { inputPoint ?? CGPoint(x: viewport.midX, y: viewport.midY) }
    }

    struct VerticalClip {
        enum Edge { case top, bottom }
        let region: AXUIElement
        let viewport: CGRect
        let edge: Edge

        nonisolated static func edge(frame: CGRect, clipped: CGRect, viewport: CGRect) -> Edge? {
            guard !viewport.isNull, !viewport.isInfinite, viewport.height > 1,
                frame == clipped, frame.height > 0, frame.height <= 1, frame.width > 1,
                frame.minX > viewport.minX, frame.maxX < viewport.maxX, viewport.contains(frame)
            else { return nil }
            if frame.minY == viewport.minY { return .top }
            if frame.maxY == viewport.maxY { return .bottom }
            return nil
        }

        nonisolated static func isExposed(frame: CGRect, clipped: CGRect, viewport: CGRect) -> Bool {
            !viewport.isNull && !viewport.isInfinite && frame == clipped && frame.width > 1 && frame.height > 1
                && viewport.contains(frame) && frame.minY > viewport.minY && frame.maxY < viewport.maxY
        }
    }

    let frame: CGRect
    let clipped: CGRect
    let exposure: Exposure?
    let verticalClip: VerticalClip?
    let mapping: WindowGeometry.WindowMapping
    let requiresExactElementHit: Bool
    var parentPath: [AXUIElement]? = nil
    var contentGroups = [AXUIElement]()

    var wheel: (hitBounds: CGRect, pageSize: CGSize) {
        // Ancestor clipping limits the wheel receiver's reachable points but
        // does not make the visible fragment its page size.
        (hitBounds: clipped, pageSize: frame.intersection(mapping.frame).size)
    }

    static func sample(
        element: AXUIElement, window: AXUIElement, mapping: WindowGeometry.WindowMapping,
        requiresExactElementHit: Bool = false, pixelScroll: (AXUIElement) -> Bool = { _ in false }
    ) throws
        -> NativeElementViewport
    {
        guard let frame = WindowGeometry.hint(element)?.frame, frame.minX.isFinite, frame.minY.isFinite,
            frame.width.isFinite, frame.height.isFinite, frame.width > 0, frame.height > 0
        else { throw DriverError("the selected element has no usable pointer geometry", code: .inputUnavailable) }
        var regions = [(node: AXUIElement, bounds: CGRect, clips: Bool, scrollArea: Bool)]()
        var current = AXAccess.element(element, kAXParentAttribute)
        var seen = [AXUIElement]()
        var knownContentPath = true
        var contentGroups = [AXUIElement]()
        let deadline = ProcessInfo.processInfo.systemUptime + 0.15
        while let node = current, seen.count < 12, !CFEqual(node, window),
            !seen.contains(where: { CFEqual($0, node) }), ProcessInfo.processInfo.systemUptime < deadline
        {
            try RequestDiagnostics.checkCancellation()
            seen.append(node)
            let role = AXAccess.read(node, kAXRoleAttribute).value as? String
            if role == kAXGroupRole { contentGroups.append(node) }
            if role == nil || [kAXWindowRole, kAXSheetRole, "AXPopover"].contains(role ?? "") {
                knownContentPath = false
            }
            if [kAXScrollAreaRole, kAXListRole, kAXTableRole, kAXOutlineRole].contains(role ?? ""),
                let bounds = WindowGeometry.hint(node)?.frame, !bounds.isEmpty
            {
                let elementRole = seen.count == 1 && role == kAXTableRole
                    ? AXAccess.read(element, kAXRoleAttribute).value as? String : nil
                regions.append((
                    node, bounds, Self.clips(role: role, distance: seen.count, elementRole: elementRole),
                    role == kAXScrollAreaRole))
            }
            current = AXAccess.element(node, kAXParentAttribute)
        }
        let clipped = regions.filter(\.clips).reduce(frame.intersection(mapping.frame)) { $0.intersection($1.bounds) }
        var exposure: Exposure?
        if clipped.isNull || clipped.isEmpty {
            // If an inner region is itself outside an outer viewport, expose
            // the outer region first. Every subsequent step resamples the same
            // element and the live ancestor chain.
            for (index, region) in regions.enumerated() {
                let viewport = regions.dropFirst(index + 1).filter(\.clips).reduce(
                    region.bounds.intersection(mapping.frame)
                ) {
                    $0.intersection($1.bounds)
                }
                guard !viewport.isNull, !viewport.isEmpty,
                    let movement = movement(frame: frame, viewport: viewport,
                                            pixelScroll: pixelScroll(region.node))
                else { continue }
                exposure = Exposure(
                    mapping: mapping, region: region.node, viewport: viewport, frame: frame,
                    direction: movement.direction, pages: movement.pages, distance: movement.distance)
                break
            }
            if exposure == nil, regions.isEmpty, current.map({ CFEqual($0, window) }) == true,
                AXAccess.read(element, "AXHidden").value as? Bool != true
            {
                exposure = try NativeWindowScrollExposure.sample(
                    frame: frame, window: window, mapping: mapping)
            }
        }
        var verticalClip: VerticalClip?
        if frame.height <= 1, exposure == nil {
            for region in regions where region.scrollArea {
                // The provider can already report the clipped sliver. The
                // edge must be a scroll area's own edge, not a window crop.
                let viewport = region.bounds.intersection(mapping.frame)
                if let edge = VerticalClip.edge(frame: frame, clipped: clipped, viewport: viewport),
                    VerticalClip.edge(frame: frame, clipped: clipped, viewport: region.bounds) == edge
                {
                    verticalClip = .init(region: region.node, viewport: region.bounds, edge: edge)
                    break
                }
            }
        }
        return NativeElementViewport(
            frame: frame, clipped: clipped, exposure: exposure, verticalClip: verticalClip, mapping: mapping,
            requiresExactElementHit: requiresExactElementHit,
            parentPath: knownContentPath && current.map({ CFEqual($0, window) }) == true ? [element] + seen + [window] : nil,
            contentGroups: contentGroups)
    }

    nonisolated static func clips(role: String?, distance: Int, elementRole: String?) -> Bool {
        role == kAXScrollAreaRole || role == kAXTableRole && distance == 1 && elementRole == kAXRowRole
    }

    nonisolated static func progressed(
        frame: CGRect, clipped: CGRect, window: CGRect, from original: CGRect, originalWindow: CGRect, viewport: CGRect,
        direction: String
    ) -> Bool {
        if !clipped.isNull && !clipped.isEmpty { return true }
        let edges: (CGRect) -> (near: CGFloat, far: CGFloat)
        switch direction {
        case "down": edges = { ($0.minY, $0.maxY) }
        case "up": edges = { (-$0.maxY, -$0.minY) }
        case "right": edges = { ($0.minX, $0.maxX) }
        case "left": edges = { (-$0.maxX, -$0.minX) }
        default: return false
        }
        let current = edges(frame.offsetBy(dx: -window.minX, dy: -window.minY))
        let prior = edges(original.offsetBy(dx: -originalWindow.minX, dy: -originalWindow.minY))
        let visible = edges(viewport.offsetBy(dx: -originalWindow.minX, dy: -originalWindow.minY))
        let before = prior.near - visible.far
        let after = current.near - visible.far
        // Completing this axis can leave the target clipped on the other.
        // Only count reduced distance or overlap on the axis just scrolled.
        guard before >= 0, current.far > visible.near else { return false }
        return after < 0 || after < before - 0.5
    }

    /// Pixel geometry only; no item order, labels, time increments or toolkit
    /// assumptions. Without a known pixel-scrolling receiver, advance
    /// at most three viewports at a time. Always measure actual progress.
    nonisolated static func movement(frame: CGRect, viewport: CGRect, pixelScroll: Bool = false)
        -> (direction: String, pages: Double, distance: Double)?
    {
        guard !frame.isEmpty, !viewport.isEmpty, !frame.intersects(viewport) else { return nil }
        let dy = frame.maxY <= viewport.minY || frame.minY >= viewport.maxY ? frame.midY - viewport.midY : 0
        let dx = frame.maxX <= viewport.minX || frame.minX >= viewport.maxX ? frame.midX - viewport.midX : 0
        let vertical = abs(dy) / viewport.height >= abs(dx) / viewport.width
        let delta = vertical ? dy : dx, size = vertical ? viewport.height : viewport.width
        guard delta.isFinite, size.isFinite, size > 0, delta != 0 else { return nil }
        let pages = max(1, abs(delta)) / size
        let direct = pixelScroll && vertical && abs(delta) < Double(Int32.max) - 1
        return (
            vertical ? (delta > 0 ? "down" : "up") : (delta > 0 ? "right" : "left"),
            direct ? pages : min(3, pages), abs(delta))
    }
}
