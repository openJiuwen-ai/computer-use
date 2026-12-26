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
    private(set) var liveInterval: CaptureInterval?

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

    /// An already owned stream fixes the physical window. Re-sample its
    /// geometry instead of re-enumerating every shareable application.
    static func current(
        _ id: CGWindowID, owner: pid_t, lookup: (CGWindowID) -> [String: Any]? = { WindowServerInfo.window($0) }
    ) -> MediaWindow? {
        guard let info = lookup(id),
            (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == owner,
            (info[kCGWindowIsOnscreen as String] as? NSNumber)?.boolValue == true,
            let bounds = info[kCGWindowBounds as String] as? [String: Any],
            let frame = CGRect(dictionaryRepresentation: bounds as CFDictionary),
            let layer = info[kCGWindowLayer as String] as? Int
        else { return nil }
        return MediaWindow(id: id, frame: frame, title: info[kCGWindowName as String] as? String, layer: layer)
    }

    private init(id: CGWindowID, frame: CGRect, title: String?, layer: Int) {
        windowID = id
        self.frame = frame
        self.title = title
        windowLayer = layer
        isOnScreen = true
        catalogue = ""
        native = nil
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

    static func windows(of app: NSRunningApplication, streaming id: CGWindowID? = nil) async throws -> [MediaWindow] {
        guard CaptureServiceChannel.shared.hasWindowService() else {
            return try await localWindows(pid: app.processIdentifier).map { MediaWindow($0, catalogue: "") }
        }
        var params: [String: Any] = ["pid": app.processIdentifier]
        params["streaming"] = id
        let interval = CaptureInterval()
        let result = try await CaptureServiceChannel.shared.call("window.catalogue", params)
        guard let key = result["catalogue"] as? String, let rows = result["windows"] as? [[String: Any]] else {
            throw DriverError("invalid media window catalogue")
        }
        return try rows.map {
            var window = try MediaWindow(fields: $0, catalogue: key)
            if window.windowID == id, result["streaming"] as? Bool == true { window.liveInterval = interval }
            return window
        }
    }
}
