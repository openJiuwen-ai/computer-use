// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

// An observed hit is specific to one screen point. A nearby candidate can
// intersect the viewport without owning its center, for example under a popup.
struct HitItem: Encodable {
    let item: Item
    let witness: [Double]?
}

struct HitFrame: Encodable {
    var items = [HitItem]()
    var probes = 0
    var missed = 0
    var references = 0
    var geometryQueries = 0
    var fetched = 0
    var direct = 0
    let incomplete = true

    mutating func hit(_ point: CGPoint) -> AXUIElement? {
        probes += 1
        var result: AXUIElement?
        guard point.x.isFinite, point.y.isFinite,
            AXUIElementCopyElementAtPosition(desktop, Float(point.x), Float(point.y), &result) == .success,
            let result else {
            missed += 1
            return nil
        }
        return result
    }
}

private func screenRect(_ node: AXUIElement) -> CGRect? {
    var raw: CFTypeRef?
    var frame = CGRect.zero
    guard AXUIElementCopyAttributeValue(node, "AXFrame" as CFString, &raw) == .success,
        let raw, CFGetTypeID(raw) == AXValueGetTypeID(),
        AXValueGetValue(unsafeDowncast(raw, to: AXValue.self), .cgRect, &frame),
        !frame.isEmpty, !frame.isInfinite else { return nil }
    return frame
}

private func scrollArea(_ hit: AXUIElement, in window: AXUIElement) -> CGRect? {
    var cursor: AXUIElement? = hit
    for _ in 0..<12 {
        guard let node = cursor, !CFEqual(node, window) else { break }
        var role: CFTypeRef?
        if AXUIElementCopyAttributeValue(node, "AXRole" as CFString, &role) == .success,
            role as? String == "AXScrollArea" { return screenRect(node) }
        cursor = element(node, "AXParent")
    }
    return nil
}

private let hitFields = ["AXRole", "AXTitle", "AXDescription", "AXValue", "AXEnabled",
                         "AXPosition", "AXSize", "AXSubrole"] as CFArray

private func item(_ node: AXUIElement, in viewport: CGRect) -> Item? {
    var raw: CFArray?
    guard AXUIElementCopyMultipleAttributeValues(node, hitFields, [], &raw) == .success,
        let values = raw as? [AnyObject], values.count == 8,
        let rect = bounds(values[5], values[6]) else { return nil }
    let part = rect.intersection(viewport)
    guard !part.isEmpty else { return nil }
    let label = text(values[1])
    let value = values[7] as? String == "AXSecureTextField" ? "" : text(values[3])
    return Item(parent: nil, role: values[0] as? String ?? "", label: label.isEmpty ? text(values[2]) : label,
                value: value.isEmpty ? nil : value, enabled: (values[4] as? NSNumber)?.boolValue,
                rect: [part.minX, part.minY, part.width, part.height])
}

private func offsets(_ length: CGFloat, sparse: Bool) -> [CGFloat] {
    if !sparse { return Array(stride(from: min(16, length / 2), to: length, by: 32)) }
    let inset = min(14, length / 4)
    return (0..<4).map { inset + CGFloat($0) * (length - 2 * inset) / 3 }
}

// When all probes hit only a full-viewport container, try locating a few
// children by vertical position. Order is a heuristic. Every returned target
// still needs a hit, and an unsuccessful search does not prove absence.
private func verticalSeeds(_ children: [AXUIElement], in viewport: CGRect, result: inout HitFrame) -> [Int] {
    var seeds = [Int]()
    for fraction in [0.125, 0.375, 0.625, 0.875] {
        let y = viewport.minY + viewport.height * fraction
        var lo = 0, hi = children.count
        while lo < hi {
            let mid = lo + (hi - lo) / 2
            result.geometryQueries += 1
            guard let rect = screenRect(children[mid]) else { break }
            if rect.maxY < y { lo = mid + 1 } else { hi = mid }
        }
        if lo < children.count { seeds.append(lo) }
    }
    return seeds
}

func sampleWindow(_ window: AXUIElement, command: Substring, point: CGPoint) -> HitFrame {
    var result = HitFrame()
    guard var viewport = screenRect(window) else { return result }
    let sparse = command != "point" && command != "grid"
    var points = [point]
    if command != "point" {
        if let center = result.hit(CGPoint(x: viewport.midX, y: viewport.midY)),
            element(center, "AXWindow") == window, let area = scrollArea(center, in: window) {
            viewport = viewport.intersection(area)
        }
        guard !viewport.isEmpty else { return result }
        points = []
        for y in offsets(viewport.height, sparse: sparse) {
            for x in offsets(viewport.width, sparse: sparse) {
                points.append(CGPoint(x: viewport.minX + x, y: viewport.minY + y))
            }
        }
    }
    var seen = Set<AXUIElement>()
    var anchors = [AXUIElement: Set<AXUIElement>]()
    var background: AXUIElement?
    for p in points.prefix(512) {
        guard viewport.contains(p), let node = result.hit(p), seen.insert(node).inserted,
            element(node, "AXWindow") == window else { continue }
        result.fetched += 1
        guard let candidate = item(node, in: viewport) else { continue }
        result.items.append(HitItem(item: candidate, witness: [p.x, p.y]))
        result.direct += 1
        // Keep the scrollbar as an observed control. Its track does not
        // describe content spacing and cannot stand in for a visible row.
        guard sparse, candidate.role != "AXScrollBar" else { continue }
        if candidate.rect[2] >= viewport.width, candidate.rect[3] >= viewport.height {
            background = node
        } else if let parent = element(node, "AXParent"), parent != window {
            anchors[parent, default: []].insert(node)
        }
    }
    if command == "adaptive", anchors.isEmpty, let background {
        anchors[background] = []
    }
    var unconfirmed = [AXUIElement: Int]()
    // Pull each parent's reference array once. Read attributes only in
    // neighborhoods of observed children. AX order need not match visual order.
    expand: for (parent, seeds) in anchors {
        var raw: CFTypeRef?
        guard AXUIElementCopyAttributeValue(parent, "AXChildren" as CFString, &raw) == .success,
            let children = raw as? [AXUIElement] else { continue }
        result.references += children.count
        let indices = seeds.isEmpty
            ? verticalSeeds(children, in: viewport, result: &result)
            : children.indices.filter { seeds.contains(children[$0]) }
        for i in indices {
            for index in max(0, i - 12)..<min(children.count, i + 13) {
                if result.fetched >= 256 { break expand }
                let node = children[index]
                guard seen.insert(node).inserted else { continue }
                result.fetched += 1
                guard let candidate = item(node, in: viewport), element(node, "AXWindow") == window else { continue }
                let r = candidate.rect
                let p = CGPoint(x: r[0] + r[2] / 2, y: r[1] + r[3] / 2)
                let witness: [Double]? = result.hit(p) == node ? [p.x, p.y] : nil
                if witness == nil { unconfirmed[node] = result.items.count }
                result.items.append(HitItem(item: candidate, witness: witness))
            }
        }
    }
    // If no direct leaf gave us spacing information, the vertical search
    // already spent the extra probe budget. Do not extrapolate empty space
    // from small isolated children as if it were a missing row of controls.
    if command == "refine" || (command == "adaptive" && result.geometryQueries == 0) {
        for p in gaps(result.items, in: viewport) {
            guard let node = result.hit(p), element(node, "AXWindow") == window else { continue }
            if let position = unconfirmed.removeValue(forKey: node) {
                let candidate = result.items[position].item
                result.items[position] = HitItem(item: candidate, witness: [p.x, p.y])
                continue
            }
            guard seen.insert(node).inserted else { continue }
            result.fetched += 1
            guard let candidate = item(node, in: viewport) else { continue }
            result.items.append(HitItem(item: candidate, witness: [p.x, p.y]))
        }
    }
    return result
}

// Generate extra probes from the measured sizes and gaps. These are hints,
// never a claim that the remaining pixels are empty or covered.
private func axes(_ spans: [(CGFloat, CGFloat)], low: CGFloat, high: CGFloat) -> [CGFloat] {
    let sizes = spans.map { $0.1 - $0.0 }.sorted()
    let typical = max(1, sizes[sizes.count / 2])
    var points = Set<CGFloat>()
    var end = low
    for (a, b) in spans.sorted(by: { $0.0 < $1.0 }) + [(high, high)] {
        if a > end + max(28, 0.6 * typical) {
            let n = min(8, max(1, Int((a - end) / typical)))
            for i in 0..<n { points.insert(end + (CGFloat(i) + 0.5) * (a - end) / CGFloat(n)) }
        }
        if b > a { points.insert((a + b) / 2) }
        end = max(b, end)
    }
    return points.sorted()
}

private func gaps(_ items: [HitItem], in viewport: CGRect) -> [CGPoint] {
    let boxes: [CGRect] = items.compactMap { entry in
        let r = entry.item.rect
        guard entry.witness != nil, entry.item.role != "AXScrollBar",
            r[2] < viewport.width, r[3] < viewport.height else { return nil }
        return CGRect(x: r[0], y: r[1], width: r[2], height: r[3])
    }
    guard !boxes.isEmpty else { return [] }
    let xs = axes(boxes.map { ($0.minX, $0.maxX) }, low: viewport.minX, high: viewport.maxX)
    let ys = axes(boxes.map { ($0.minY, $0.maxY) }, low: viewport.minY, high: viewport.maxY)
    var points = [CGPoint]()
    for y in ys.prefix(64) {
        for x in xs.prefix(64) {
            let p = CGPoint(x: x, y: y)
            if !boxes.contains(where: { $0.contains(p) }) { points.append(p) }
            if points.count == 64 { return points }
        }
    }
    return points
}
