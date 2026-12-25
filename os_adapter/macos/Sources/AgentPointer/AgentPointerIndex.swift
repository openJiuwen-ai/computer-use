// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Decode the already-sent observation on the subscriber. No provider calls or
/// shared native objects. Only a centre, a role and an expiry survive the scan.
struct AgentPointerIndex {
    private typealias Record = [String: Any]
    private var elements = [String: (CGPoint, String?, TimeInterval)]()

    private static func coordinate(_ data: Any, _ name: String) -> CGFloat? {
        guard let fields = (data as? Record)?["fields"] as? [[Any]] else { return nil }
        for pair in fields where pair.count == 2 && pair[0] as? String == name {
            let value = (pair[1] as? Record)?["data"]
            if let number = value as? NSNumber { return CGFloat(number.doubleValue) }
            if (value as? Record)?["float"] as? String == "-0" { return 0 }
        }
        return nil
    }

    mutating func update(_ line: Data, roles: AgentPointerRoles?, now: TimeInterval) {
        guard let reply = try? JSONSerialization.jsonObject(with: line) as? Record,
              let result = reply["result"] as? Record, let nodes = result["nodes"] as? [Record]
        else { return }
        for node in nodes.prefix(4096) {
            guard let id = node["id"] as? String, let properties = node["properties"] as? [Record] else { continue }
            var x: CGFloat?, y: CGFloat?, width: CGFloat?, height: CGFloat?, role: String?, subrole: String?
            var editable = false, disabled = false, busy = false
            for field in properties {
                guard let key = field["key"] as? [String], key.count == 2, key[0] == "macos.ax",
                      let data = (field["value"] as? Record)?["data"] else { continue }
                switch key[1] {
                case "AXPosition":
                    x = Self.coordinate(data, "x")
                    y = Self.coordinate(data, "y")
                case "AXSize":
                    width = Self.coordinate(data, "width")
                    height = Self.coordinate(data, "height")
                case "AXEditable": editable = data as? Bool == true
                case "AXEnabled": disabled = data as? Bool == false
                case "AXElementBusy": busy = data as? Bool == true
                case "AXRole": role = (data as? String).flatMap { roles?.elements[$0.lowercased()] }
                case "AXSubrole": subrole = (data as? String).flatMap { roles?.elements[$0.lowercased()] }
                default: break
                }
            }
            guard let x, let y, let width, let height else { continue }
            let rect = CGRect(x: x, y: y, width: width, height: height)
            guard AgentPointerGeometry.valid(rect) else { elements[id] = nil; continue }
            if elements.count >= 8192 { elements.removeAll(keepingCapacity: true) }
            let base = editable ? "text" : subrole ?? role
            let cue = disabled ? "not-allowed" : busy ? "progress" : base
            elements[id] = (CGPoint(x: rect.midX, y: rect.midY), cue, now)
        }
    }

    func lookup(_ reference: String, in window: AgentPointerSurface?, now: TimeInterval) -> (CGPoint, String?)? {
        guard let (point, role, sample) = elements[reference], now - sample <= 30,
              window?.frame.contains(point) != false else { return nil }
        return (point, role)
    }
}
