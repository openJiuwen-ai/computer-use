// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
@preconcurrency import ScreenCaptureKit

/// No SDK handles or titles survive the initial window selection. Producer keys
/// exist only inside a CaptureEndpoint authenticated for this login/host/build.
struct FrameStreamTarget {
    struct Key: Hashable {
        let process: NativeProcessIdentity?
        let id: UInt32
        let kind: String
        let width: Int
        let height: Int
        let crop: CGRect?
        // Different display filters cannot share the same producer.
        var passiveWindow: String? = nil
        var displayFrame: CGRect? = nil
    }

    let key: Key
    let filter: SCContentFilter
    let frame: CGRect
    var width: Int { Int(key.crop?.width ?? CGFloat(key.width)) }
    var height: Int { Int(key.crop?.height ?? CGFloat(key.height)) }
    var scale: CGSize {
        CGSize(width: CGFloat(key.width) / frame.width, height: CGFloat(key.height) / frame.height)
    }

    static let stale = DriverError("the original stream window is unavailable", code: .staleTarget)

    /// A scoped SDK reference is valid only in the driver that issued it.
    @MainActor static func bind(
        _ params: inout [String: Any], directory: NativeDirectory,
        direct: (CGWindowID) -> [[String: Any]]? = {
            CGWindowListCopyWindowInfo(.optionIncludingWindow, $0) as? [[String: Any]]
        },
        declared: @MainActor (pid_t, CGWindowID, AXUIElement?) throws -> Void = NativeDirectory.requireCaptureDeclaration
    ) throws {
        let renewing = params["incarnation"] != nil
        var target: AXUIElement?
        if let scope = params.removeValue(forKey: "surface") {
            guard let id = scope as? String, let surface = directory.surface(id), let native = surface.native,
                  params["pid"] == nil || params["pid"] as? pid_t == native.process.pid,
                  params["windowId"] == nil || params["windowId"] as? CGWindowID == native.mapping.id,
                  params["incarnation"] == nil || params["incarnation"] as? String == native.process.incarnation
            else { throw stale }
            try directory.validateWindow(surface)
            params["pid"] = native.process.pid
            params["windowId"] = native.mapping.id
            params["incarnation"] = native.process.incarnation
            if surface.declaredCaptureWindowID == native.mapping.id { target = surface.element }
        }
        // A close animation also changes bounds. Descriptions, the all-window
        // catalogue and ScreenCaptureKit can retain the closed ID after it
        // disappears from direct lookup. Require current evidence on renewal.
        guard renewing, let (owner, id) = try exact(params) else { return }
        if let row = direct(id)?.first(where: { ($0[kCGWindowNumber as String] as? NSNumber)?.uint32Value == id }) {
            guard (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == owner.pid else { throw stale }
            return
        }
        try declared(owner.pid, id, target)
    }

    static func exact(_ params: [String: Any]) throws -> (NativeProcessIdentity, CGWindowID)? {
        guard params["pid"] != nil || params["windowId"] != nil || params["incarnation"] != nil else { return nil }
        guard let pid = params["pid"] as? pid_t, pid > 0, let id = params["windowId"] as? CGWindowID, id > 0,
              let owner = NativeProcessIdentity.read(pid),
              params["incarnation"] == nil || params["incarnation"] as? String == owner.incarnation
        else { throw stale }
        return (owner, id)
    }

    /// Prefer the window retained with the AX sample. Pixel-only stability
    /// checks use the front application's visible window without reading AX.
    @MainActor static func display(_ params: [String: Any]) throws -> [String: Any] {
        let geometry = try DesktopCapture.geometry()
        var window: CGRect?
        if let rect = params["bounds"] as? [Int], rect.count == 4 {
            window = CGRect(x: rect[0], y: rect[1], width: rect[2], height: rect[3])
        } else if geometry.displays.count > 1,
                  let pid = NSWorkspace.shared.frontmostApplication?.processIdentifier,
                  let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements],
                                                       kCGNullWindowID) as? [[String: Any]] {
            let normal = rows.filter { ($0[kCGWindowLayer as String] as? Int) == 0 }
            window = DesktopCapture.surfaces(normal).first { $0.pid == pid }?.frame
        }
        let selected = geometry.display(for: window, primary: CGMainDisplayID())
        let frame = selected.frame
        return ["display": ["id": String(selected.id), "x": frame.minX, "y": frame.minY,
                            "width": frame.width, "height": frame.height,
                            "pixelWidth": selected.pixelsWide, "pixelHeight": selected.pixelsHigh] as [String: Any]]
    }

    @MainActor static func resolve(_ params: [String: Any]) async throws -> Self {
        let passive = params["passiveWindow"] as? String
        let selector = params["selector"] as? String ?? ""
        let title = params["title"] as? String ?? ""
        let identity = try exact(params)
        guard let kind = params["kind"] as? String, ["desktop", "region", "window", "app"].contains(kind),
              kind != "desktop" || identity == nil, (kind == "region") == (params["region"] != nil)
        else { throw DriverError("invalid frame stream scope", code: .invalidRequest) }
        let content = try await ScreenCaptureReply.catalogue(false, onScreenWindowsOnly: identity == nil)
        try RequestDiagnostics.checkCancellation()
        let filter: SCContentFilter
        let frame: CGRect
        let id: UInt32
        let owner: NativeProcessIdentity?
        if kind == "desktop" || (kind == "region" && identity == nil && selector.isEmpty && title.isEmpty) {
            let requested = params["displayId"] as? String
            let target = requested ?? String(CGMainDisplayID())
            let match = content.displays.first { String($0.displayID) == target }
            guard let display = match ?? (requested == nil ? content.displays.first : nil)
            else { throw DriverError("desktop display unavailable", code: .desktopUnavailable) }
            filter = DesktopCapture.displayFilter(
                display, in: content, host: passive.flatMap(NativeDesktopDecoration.PassiveWindow.init))
            frame = display.frame
            id = display.displayID
            owner = nil
        } else {
            let window: SCWindow
            if let (process, number) = identity {
                guard let match = content.windows.first(where: {
                    $0.windowID == number && $0.owningApplication?.processID == process.pid
                }), NativeProcessIdentity.read(process.pid) == process else { throw stale }
                window = match
                owner = process
            } else {
                // Only a fresh, unbound app selector may pick a preferred window.
                let candidates = content.windows.filter { item in
                    guard item.isOnScreen, item.frame.width > 1, item.frame.height > 1,
                          title.isEmpty || item.title == title else { return false }
                    guard !selector.isEmpty else { return !title.isEmpty }
                    return [item.owningApplication?.applicationName, item.owningApplication?.bundleIdentifier]
                        .contains { $0?.range(of: selector, options: .caseInsensitive) != nil }
                }
                guard title.isEmpty || candidates.count == 1,
                      let match = candidates.max(by: { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height }),
                      let pid = match.owningApplication?.processID, let process = NativeProcessIdentity.read(pid)
                else { throw stale }
                window = match
                owner = process
            }
            filter = SCContentFilter(desktopIndependentWindow: window)
            frame = window.frame
            id = window.windowID
        }
        let scale = CGFloat(filter.pointPixelScale)
        guard frame.width.isFinite, frame.height.isFinite, frame.width > 1, frame.height > 1, scale > 0,
              frame.width * scale <= 32768, frame.height * scale <= 32768 else { throw stale }
        let width = Int((frame.width * scale).rounded(.up))
        let height = Int((frame.height * scale).rounded(.up))
        let crop = try region(params["region"], width: width, height: height)
        return Self(key: Key(process: owner, id: id, kind: kind, width: width, height: height, crop: crop,
                             passiveWindow: owner == nil ? passive : nil, displayFrame: owner == nil ? frame : nil),
                    filter: filter, frame: frame)
    }

    static func region(_ value: Any?, width: Int, height: Int) throws -> CGRect? {
        guard let value else { return nil }
        guard let region = value as? [String: Any], let x = region["x"] as? Int, let y = region["y"] as? Int,
              let w = region["width"] as? Int, let h = region["height"] as? Int, w > 0, h > 0,
              x < width, y < height, x > -w, y > -h else {
            throw DriverError("frame stream region is empty", code: .invalidRequest)
        }
        return CGRect(x: max(0, x), y: max(0, y),
                      width: min(w + min(0, x), width - max(0, x)), height: min(h + min(0, y), height - max(0, y)))
    }
}
