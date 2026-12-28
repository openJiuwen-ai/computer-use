// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import ApplicationServices
import Foundation

/// One observation of one web document. Search supplies candidates, never parentage.
struct VisibleWebArea {
    typealias Element = AXUIElement
    typealias Sample = ([VisibleWindow.Slot], [String], [String], Int?, TimeInterval) throws -> Void
    let packets: [Element: AXAttributeReader.Packet]

    static func applies(role: String, viewport: NativeInspectQuery.Viewport) -> Bool {
        role == "AXWebArea" && viewport != .lookup
    }

    func members(_ children: [Element]) -> [Element] {
        children.filter { packets[$0] != nil }
    }

    @MainActor static func collect(
        root: Element, children: [Element], hits: [Element], excluding seen: Set<Element>, remaining: Int,
        ordinary: [String], complete: [String], focused: Element?, scope: VisibleWindow.Scope, until deadline: TimeInterval,
        sample: Sample = VisibleWindow.sample
    ) throws -> VisibleWebArea? {
        // Keep the window profile's name, state, geometry and identity fields. AXParent is
        // a private final slot, never an independently published edge to another window.
        func webKeys(_ names: [String]) -> [String] {
            names.filter { $0 != "AXValueDescription" && $0 != "AXModal" && $0 != "AXDisclosing" } + ["AXParent"]
        }
        let regular = webKeys(ordinary), full = webKeys(complete)
        guard let roleIndex = regular.firstIndex(of: "AXRole") else { return nil }
        var scheduled = Set<Element>()
        var pending = hits.filter { $0 != root && !seen.contains($0) && scheduled.insert($0).inserted }
        guard !pending.isEmpty, pending.count <= remaining else { return nil }
        var packets = [Element: AXAttributeReader.Packet]()
        var edges = [Element: [Element]]()
        var required = Set<Element>()
        while !pending.isEmpty {
            var parents = [Element]()
            for start in stride(from: 0, to: pending.count, by: 128) {
                try RequestDiagnostics.checkCancellation()
                guard ProcessInfo.processInfo.systemUptime < deadline else { return nil }
                let batch = pending[start..<min(start + 128, pending.count)]
                let slots = batch.map { VisibleWindow.Slot($0, parent: 0, scope: scope) }
                let focus = focused.flatMap { batch.firstIndex(of: $0) }.map { $0 - start }
                try sample(slots, regular, full, focus, deadline)
                for (i, slot) in slots.enumerated() {
                    let keys = i == focus ? full : regular
                    guard let packet = try slot.packet(keys, until: deadline),
                          let childIndex = packet.fields.firstIndex(of: "AXChildren") else { return nil }
                    let values = packet.raw as [AnyObject]
                    guard let role = values[roleIndex] as? String,
                          let children = VisibleWindow.childArray(values[childIndex]),
                          let parent = values.last else { return nil }
                    // A parent reported by search can be an ancestor of the document itself.
                    guard role != "AXApplication", role != "AXWindow" else { return nil }
                    packets[slot.element] = packet
                    edges[slot.element] = children
                    if role != "AXGroup" { required.insert(slot.element) }
                    if CFGetTypeID(parent) == AXUIElementGetTypeID() {
                        let element = unsafeDowncast(parent, to: AXUIElement.self)
                        if element != root, !seen.contains(element), scheduled.insert(element).inserted {
                            guard scheduled.count <= remaining else { return nil }
                            parents.append(element)
                        }
                    }
                }
            }
            pending = parents
        }

        // Chromium may return extra groups that don't exist in AXChildren. Never
        // invent links for them. A disconnected control or text needs ordinary traversal.
        var connected = Set<Element>()
        var queue = children
        while let element = queue.popLast() {
            guard let descendants = edges[element], connected.insert(element).inserted else { continue }
            queue.append(contentsOf: descendants)
        }
        guard !connected.isEmpty, required.isSubset(of: connected) else { return nil }
        return VisibleWebArea(packets: packets.filter { connected.contains($0.key) })
    }
}
