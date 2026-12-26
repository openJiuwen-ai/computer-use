// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// Read only in the UI helper. A global cursor elsewhere belongs to the human.
@MainActor enum AgentPointerCursor {
    static var mouseLocation: CGPoint {
        let point = NSEvent.mouseLocation
        return CGPoint(x: point.x, y: CGDisplayBounds(CGMainDisplayID()).height - point.y)
    }

    static let standard: [(NSCursor, String)] = {
        var list: [(NSCursor, String)] = [
            (.iBeam, "text"), (.iBeamCursorForVerticalLayout, "vertical-text"),
            (.crosshair, "crosshair"), (.pointingHand, "link"), (.openHand, "grab"), (.closedHand, "grabbing"),
            (.dragCopy, "copy"), (.dragLink, "alias"), (.contextualMenu, "context-menu"),
            (.operationNotAllowed, "not-allowed")
        ]
        if #available(macOS 15, *) {
            list += [(.zoomIn, "zoom-in"), (.zoomOut, "zoom-out"),
                     (.columnResize, "col-resize"), (.rowResize, "row-resize"),
                     (.columnResize(directions: .left), "col-resize"),
                     (.columnResize(directions: .right), "col-resize"),
                     (.rowResize(directions: .up), "row-resize"),
                     (.rowResize(directions: .down), "row-resize")]
            let edges: [(NSCursor.FrameResizePosition, String)] = [
                (.top, "ns-resize"), (.bottom, "ns-resize"), (.left, "ew-resize"), (.right, "ew-resize"),
                (.topLeft, "nwse-resize"), (.bottomRight, "nwse-resize"),
                (.topRight, "nesw-resize"), (.bottomLeft, "nesw-resize")
            ]
            for (edge, name) in edges {
                for directions: NSCursor.FrameResizeDirection.Set in [.all, .inward, .outward] {
                    list.append((.frameResize(position: edge, directions: directions), name))
                }
            }
        } else {
            list += [(.resizeLeftRight, "ew-resize"), (.resizeLeft, "ew-resize"), (.resizeRight, "ew-resize"),
                     (.resizeUpDown, "ns-resize"), (.resizeUp, "ns-resize"), (.resizeDown, "ns-resize")]
        }
        return list
    }()

    private static let images = standard.compactMap { cursor, role in
        cursor.image.tiffRepresentation.map { ($0, role) }
    }

    static func role(at point: CGPoint) -> String? {
        guard hypot(point.x - mouseLocation.x, point.y - mouseLocation.y) <= 1,
              let cursor = NSCursor.currentSystem, let bytes = cursor.image.tiffRepresentation else { return nil }
        return images.first(where: { $0.0 == bytes })?.1
    }

    static func resolve(
        state: AgentPointerAppearance.State, role: String?, system: String?,
        activeFor: Double, gesture: Bool, drop: Bool
    ) -> String? {
        if drop { return "drop" }
        if gesture || state == .pressed || state == .holding { return nil }
        if state == .dragging {
            if system == "not-allowed" { return "no-drop" }
            return system.flatMap { ["grabbing", "alias", "copy", "move"].contains($0) ? $0 : nil }
        }
        if activeFor >= 1.8 { return "wait" }
        if activeFor >= 0.65 { return "progress" }
        if role == "text" && system != "vertical-text" { return role }
        if let role, ["copy", "zoom-in", "zoom-out", "help", "context-menu"].contains(role) { return role }
        return system ?? role
    }
}
