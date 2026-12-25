// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
@preconcurrency import ScreenCaptureKit

enum MediaWindowMapping {
    static func encode(_ mapping: WindowGeometry.WindowMapping) -> [String: Any] {
        var fields: [String: Any] = [
            "id": mapping.id, "pid": mapping.pid, "x": mapping.frame.origin.x, "y": mapping.frame.origin.y,
            "width": mapping.frame.width, "height": mapping.frame.height,
            "pixelsWide": mapping.width, "pixelsHigh": mapping.height
        ]
        fields["title"] = mapping.title
        return fields
    }

    static func decode(_ fields: [String: Any]) throws -> WindowGeometry.WindowMapping {
        guard let id = fields["id"] as? CGWindowID, id > 0, let pid = fields["pid"] as? pid_t, pid > 0,
            let wide = fields["pixelsWide"] as? Int, let high = fields["pixelsHigh"] as? Int, wide > 0, high > 0
        else { throw DriverError("invalid capture window mapping", code: .invalidRequest) }
        return try .init(id: id, pid: pid, frame: frame(fields), title: fields["title"] as? String, width: wide, height: high)
    }

    static func frame(_ fields: [String: Any]) throws -> CGRect {
        guard let x = fields["x"] as? Double, let y = fields["y"] as? Double,
              let width = fields["width"] as? Double, let height = fields["height"] as? Double,
              [x, y, width, height].allSatisfy(\.isFinite), width > 0, height > 0
        else { throw DriverError("invalid capture frame", code: .invalidRequest) }
        return CGRect(x: x, y: y, width: width, height: height)
    }
}

/// Immutable values used by the execution driver's existing AX/native window selection.
@MainActor struct MediaWindow {
    let windowID: CGWindowID
    let frame: CGRect
    let title: String?
    let isOnScreen: Bool
    let windowLayer: Int
    let catalogue: String
    let native: SCWindow?

    init(_ window: SCWindow, catalogue: String) {
        self.catalogue = catalogue
        native = window
        windowID = window.windowID
        frame = window.frame
        title = window.title
        isOnScreen = window.isOnScreen
        windowLayer = window.windowLayer
    }

    init(fields: [String: Any], catalogue: String) throws {
        guard let id = fields["id"] as? CGWindowID, let layer = fields["layer"] as? Int,
              let onScreen = fields["onScreen"] as? Bool
        else { throw DriverError("invalid screen capture catalogue") }
        self.catalogue = catalogue
        native = nil
        windowID = id
        windowLayer = layer
        isOnScreen = onScreen
        frame = try MediaWindowMapping.frame(fields)
        title = fields["title"] as? String
    }

    var fields: [String: Any] {
        var value: [String: Any] = [
            "id": windowID, "layer": windowLayer, "onScreen": isOnScreen, "x": frame.origin.x, "y": frame.origin.y,
            "width": frame.width, "height": frame.height
        ]
        value["title"] = title
        return value
    }

    static func localWindows(pid: pid_t) async throws -> [SCWindow] {
        let content = try await ScreenCaptureReply.catalogue(false, onScreenWindowsOnly: false)
        return content.windows.filter {
            $0.owningApplication?.processID == pid && $0.frame.width > 1 && $0.frame.height > 1
        }
    }

    static func windows(of app: NSRunningApplication) async throws -> [MediaWindow] {
        guard CaptureServiceChannel.shared.hasWindowService() else {
            return try await localWindows(pid: app.processIdentifier).map { MediaWindow($0, catalogue: "") }
        }
        let result = try await CaptureServiceChannel.shared.call("window.catalogue", ["pid": app.processIdentifier])
        guard let key = result["catalogue"] as? String, let rows = result["windows"] as? [[String: Any]] else {
            throw DriverError("invalid media window catalogue")
        }
        return try rows.map { try MediaWindow(fields: $0, catalogue: key) }
    }
}
