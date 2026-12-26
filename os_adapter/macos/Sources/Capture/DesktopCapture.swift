// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreGraphics
@preconcurrency import ScreenCaptureKit

/// Desktop observation does not traverse AX, select an application or change
/// focus. Retained mappings only translate image pixels to screen points.
@MainActor final class DesktopCapture {
    private let applications: ApplicationDiscovery
    init(applications: ApplicationDiscovery) { self.applications = applications }
    struct Mapping {
        let geometry: DesktopGeometry
        let captured: Set<CGDirectDisplayID>
    }
    struct Surface: Equatable {
        let id: CGWindowID
        let pid: pid_t
        let frame: CGRect
    }
    let scope = UUID().uuidString
    private var mappings = [String: Mapping]()
    private var order = [String]()
    private static let background = CGColor(gray: 0.18, alpha: 1)

    static func geometry(maxDimension: Int = 4096) throws -> DesktopGeometry {
        var count: UInt32 = 0
        guard CGGetActiveDisplayList(0, nil, &count) == .success, count > 0, count <= 32 else {
            throw DriverError("active desktop displays unavailable", code: .desktopUnavailable)
        }
        var ids = [CGDirectDisplayID](repeating: 0, count: Int(count))
        guard CGGetActiveDisplayList(count, &ids, &count) == .success else {
            throw DriverError("cannot enumerate displays", code: .desktopUnavailable)
        }
        let displays = try ids.prefix(Int(count)).filter { CGDisplayMirrorsDisplay($0) == kCGNullDirectDisplay }.map {
            id in
            guard let mode = CGDisplayCopyDisplayMode(id) else {
                throw DriverError("display mode unavailable", code: .desktopUnavailable)
            }
            return DesktopGeometry.Display(
                id: id, frame: CGDisplayBounds(id), pixelsWide: mode.pixelWidth, pixelsHigh: mode.pixelHeight,
                rotation: CGDisplayRotation(id))
        }
        return try DesktopGeometry(displays, maxDimension: maxDimension)
    }

    func observed(_ ref: String) throws -> Mapping {
        guard let value = mappings[ref] else {
            throw DriverError("desktop observation expired", code: .staleTarget)
        }
        return value
    }

    private static func recipient() -> NativeProcessIdentity? {
        NSWorkspace.shared.frontmostApplication.flatMap { NativeProcessIdentity.read($0.processIdentifier) }
    }

    static func surfaces(_ raw: [[String: Any]]) -> [Surface] {
        raw.compactMap { item in
            guard !NativeDesktopDecoration.isDecoration(item), (item[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 1 > 0,
                let id = (item[kCGWindowNumber as String] as? NSNumber)?.uint32Value,
                let pid = (item[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value,
                let rect = item[kCGWindowBounds as String] as? [String: Any],
                let frame = CGRect(dictionaryRepresentation: rect as CFDictionary), frame.width > 0, frame.height > 0
            else { return nil }
            return Surface(id: id, pid: pid, frame: frame)
        }
    }

    private func rectangle(_ rect: CGRect) -> [String: Double] {
        ["x": rect.minX, "y": rect.minY, "width": rect.width, "height": rect.height]
    }

    private static func visibleWindows(_ raw: [[String: Any]], geometry: DesktopGeometry? = nil) -> [[String: Any]] {
        raw.filter { item in
            guard !NativeDesktopDecoration.isDecoration(item), (item[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 1 > 0,
                let rawRect = item[kCGWindowBounds as String] as? [String: Any],
                let rect = CGRect(dictionaryRepresentation: rawRect as CFDictionary), rect.width > 0, rect.height > 0
            else { return false }
            return geometry?.displays.contains(where: { $0.frame.intersects(rect) }) ?? true
        }
    }

    /// The image and metadata requests share only window discovery and identity
    /// retention. The latter never prepares capture or creates a pixel mapping.
    private func windowRows(
        _ raw: [[String: Any]], geometry: DesktopGeometry? = nil, appName: String? = nil,
        frontmost: NSRunningApplication? = nil,
        retainWindow: (NativeWindows.Window, NSRunningApplication) -> [String: Any]
    ) throws -> (windows: [[String: Any]], omitted: Int, unresolved: Bool) {
        let nativeWindows = Dictionary(
            NativeWindows.catalogue(raw).map { ($0.mapping.id, $0) }, uniquingKeysWith: { first, _ in first })
        var owners = [pid_t: NSRunningApplication]()
        var windows = [[String: Any]](), omitted = 0, unresolved = false
        for item in raw {
            try RequestDiagnostics.checkCancellation()
            let pid = (item[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value
            let id = (item[kCGWindowNumber as String] as? NSNumber)?.uint32Value
            let native = id.flatMap { nativeWindows[$0] }
            let app: NSRunningApplication?
            if let native {
                let owner = owners[native.process.pid] ?? NativeWindows.discoveryOwner(native)
                owners[native.process.pid] = owner
                app = owner
            } else { app = pid.flatMap { NSRunningApplication(processIdentifier: $0) } }
            let name = app?.localizedName ?? item[kCGWindowOwnerName as String] as? String ?? "Unknown application"
            if let appName {
                guard name.utf8.elementsEqual(appName.utf8) else { continue }
                guard let app, let native else {
                    unresolved = true
                    continue
                }
                guard windows.count < 256 else {
                    omitted += 1
                    continue
                }
                guard let selector = applications.selector(for: app) else {
                    unresolved = true
                    continue
                }
                windows.append([
                    "selector": selector, "window": retainWindow(native, app),
                    "nativeIdentity": ["pid": Int(native.process.pid), "windowId": Int(native.mapping.id)],
                    "appIsForeground": frontmost.map { app.isEqual($0) } as Any? ?? NSNull(),
                ])
            } else if let geometry {
                // Image rows include non-selectable windows for hit testing.
                let rect = CGRect(dictionaryRepresentation: item[kCGWindowBounds as String] as! CFDictionary)!
                var row: [String: Any] = [
                    "app": String(name.prefix(512)),
                    "title": String((item[kCGWindowName as String] as? String ?? "").prefix(512)),
                    "rect": rectangle(geometry.rect(rect.intersection(geometry.bounds)))
                ]
                if let app, let selector = applications.selector(for: app) {
                    row["selector"] = selector
                    if let native { row["window"] = retainWindow(native, app) }
                }
                windows.append(row)
            }
        }
        return (windows, omitted, unresolved)
    }

    func windowCatalogue(
        appName: String, retainWindow: (NativeWindows.Window, NSRunningApplication) -> [String: Any]
    ) throws -> (windows: [[String: Any]], stopReasons: [String]) {
        try BackgroundTarget.validateDesktop()
        let frontmost = NSWorkspace.shared.frontmostApplication
        guard let raw = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
            as? [[String: Any]]
        else { return ([], ["WindowServer catalogue unavailable"]) }
        let result = try windowRows(
            Self.visibleWindows(raw), appName: appName, frontmost: frontmost, retainWindow: retainWindow)
        var reasons = [String]()
        if result.omitted > 0 { reasons.append("\(result.omitted) matching windows exceeded the catalogue limit") }
        if result.unresolved { reasons.append("Some matching windows have no confirmed native identity") }
        return (result.windows, reasons)
    }

    static func captureDisplays(
        _ displays: [DesktopGeometry.Display], paint: (DesktopGeometry.Display) async throws -> Void
    ) async throws -> (captured: Set<CGDirectDisplayID>, failures: [CGDirectDisplayID: String]) {
        var captured = Set<CGDirectDisplayID>()
        var failures = [CGDirectDisplayID: String]()
        for display in displays {
            try RequestDiagnostics.checkObservationBudget()
            do {
                try await paint(display)
                captured.insert(display.id)
            } catch {
                try RequestDiagnostics.rethrowCancellation(error)
                if let refusal = WindowCaptureRefused.systemResponse(error) { throw refusal }
                if error is ObservationBudgetExceeded { throw error }
                try RequestDiagnostics.checkObservationBudget()
                failures[display.id] = String(describing: error)
            }
        }
        return (captured, failures)
    }

    struct DesktopPixels {
        let png: String?
        let captured: Set<CGDirectDisplayID>
        let failures: [CGDirectDisplayID: String]

        var fields: [String: Any] {
            var value: [String: Any] = [
                "captured": Array(captured), "failures": failures.map { ["id": $0.key, "error": $0.value] as [String: Any] }
            ]
            value["png"] = png
            return value
        }
    }

    static func capturePixels(_ geometry: DesktopGeometry) async throws -> DesktopPixels {
        guard CaptureServiceChannel.isAvailable else { return try await localPixels(geometry, host: NativeDesktopDecoration.hostWindow) }
        let value = try await requestDesktopPixels(["maxDimension": geometry.maxDimension, "displays": geometry.captureLayout])
        guard let ids = value["captured"] as? [CGDirectDisplayID], let errors = value["failures"] as? [[String: Any]],
              ids.isEmpty || value["png"] is String else { throw DriverError("invalid desktop capture response") }
        var failures = [CGDirectDisplayID: String]()
        for error in errors {
            guard let id = error["id"] as? CGDirectDisplayID, let message = error["error"] as? String else {
                throw DriverError("invalid display capture result")
            }
            failures[id] = message
        }
        return DesktopPixels(png: value["png"] as? String, captured: Set(ids), failures: failures)
    }

    /// A desktop read has no input or sharing transaction to replay. Once its connection is lost,
    /// the new service checks the same display layout and permission again under the original cutoff.
    static func requestDesktopPixels(
        _ params: [String: Any], host: NativeDesktopDecoration.PassiveWindow? = NativeDesktopDecoration.hostWindow,
        send: @MainActor ([String: Any]) async throws -> [String: Any] = {
            try await CaptureServiceChannel.shared.call("desktop.pixels", $0)
        }
    ) async throws -> [String: Any] {
        // The capture service outlives individual clients. Bind the overlay
        // to this read and its reconnect, never to the launching client.
        var params = params
        params["passiveWindow"] = host.map { "\($0.owner):\($0.number)" }
        do { return try await send(params) }
        catch is CaptureConnectionLost {
            try RequestDiagnostics.checkObservationBudget()
            return try await send(params)
        }
    }

    /// Both single shots and live desktop/region streams see the pixels
    /// underneath the same click-through decorations. Leave other windows alone.
    static func displayFilter(
        _ display: SCDisplay, in content: SCShareableContent, host: NativeDesktopDecoration.PassiveWindow?
    ) -> SCContentFilter {
        let decorations = content.windows.filter { window in
            NativeDesktopDecoration.isDecoration(
                id: window.windowID, pid: window.owningApplication?.processID ?? 0, title: window.title, host: host)
        }
        return SCContentFilter(display: display, excludingWindows: decorations)
    }

    static func localPixels(
        _ geometry: DesktopGeometry, host: NativeDesktopDecoration.PassiveWindow? = NativeDesktopDecoration.hostWindow,
        catalogue: @MainActor (Bool, Bool) async throws -> SCShareableContent = ScreenCaptureReply.catalogue
    ) async throws -> DesktopPixels {
        var captured: Set<CGDirectDisplayID>, failures: [CGDirectDisplayID: String]
        try RequestDiagnostics.checkObservationBudget()
        let visibility = NativeDecorationCapture()
        defer { visibility.finish() }
        // An existing panel can be ordered back in between enumeration and capture.
        let content = try await catalogue(false, false)
        try RequestDiagnostics.checkObservationBudget()
        guard
            let canvas = CGContext(
                data: nil, width: geometry.width, height: geometry.height, bitsPerComponent: 8, bytesPerRow: 0,
                space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
        else { throw DriverError("cannot allocate desktop canvas") }
        canvas.setFillColor(Self.background)
        canvas.fill(CGRect(x: 0, y: 0, width: geometry.width, height: geometry.height))
        (captured, failures) = try await Self.captureDisplays(geometry.displays) { display in
            guard let native = content.displays.first(where: { $0.displayID == display.id }),
                native.frame == display.frame
            else { throw DriverError("display is absent or changed in capture service") }
            let rect = geometry.rect(display.frame)
            let configuration = SCStreamConfiguration()
            configuration.width = max(1, Int(ceil(rect.width)))
            configuration.height = max(1, Int(ceil(rect.height)))
            configuration.showsCursor = false
            configuration.scalesToFit = true
            let filter = displayFilter(native, in: content, host: host)
            if #available(macOS 14.2, *) { filter.includeMenuBar = true }
            try RequestDiagnostics.checkObservationBudget()
            let image = try await ScreenCaptureReply.image(
                contentFilter: filter, configuration: configuration)
            try RequestDiagnostics.checkObservationBudget()
            guard image.width == configuration.width, image.height == configuration.height else {
                throw DriverError("unexpected display image dimensions")
            }
            canvas.draw(
                image,
                in: CGRect(
                    x: rect.minX, y: Double(geometry.height) - rect.maxY, width: rect.width,
                    height: rect.height))
        }
        if !captured.isEmpty {
            try RequestDiagnostics.checkObservationBudget()
            guard let image = canvas.makeImage() else { throw DriverError("cannot render desktop canvas") }
            let png = try CapturedImage.encodePNG(
                image, creationFailure: "cannot encode desktop PNG",
                finalizationFailure: "cannot encode desktop PNG",
                checkBeforeFinalize: RequestDiagnostics.checkObservationBudget)
            return DesktopPixels(png: png, captured: captured, failures: failures)
        }
        return DesktopPixels(png: nil, captured: captured, failures: failures)
    }

    func read(maxDimension: Int = 4096, retainedCaptures: Set<String> = [], retainWindow: (NativeWindows.Window, NSRunningApplication) -> [String: Any]) async throws -> [String: Any] {
        try RequestDiagnostics.checkObservationBudget()
        try BackgroundTarget.validateDesktop()
        let geometry = try Self.geometry(maxDimension: maxDimension)
        let beforeRecipient = Self.recipient()
        let beforeWindows =
            CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
            as? [[String: Any]]
        let permission = CGPreflightScreenCaptureAccess()
        var failures = [CGDirectDisplayID: String](), captured = Set<CGDirectDisplayID>()
        var screenshot: CapturedImage?
        let interval = CaptureInterval()
        if permission {
            do {
                let pixels = try await Self.capturePixels(geometry)
                captured = pixels.captured
                failures = pixels.failures
                screenshot = pixels.png.map {
                    CapturedImage(png: $0, width: geometry.width, height: geometry.height, interval: interval)
                }
            } catch {
                try RequestDiagnostics.rethrowCancellation(error)
                // Refusal or exhaustion of the image budget ends the image
                // attempt. The request can still return its desktop catalogue.
                for display in geometry.displays { failures[display.id] = String(describing: error) }
                captured.removeAll()
                screenshot = nil
            }
        } else {
            for display in geometry.displays { failures[display.id] = "screen recording permission denied" }
        }
        try RequestDiagnostics.checkCancellation()
        try BackgroundTarget.validateDesktop()
        guard try Self.geometry(maxDimension: maxDimension) == geometry else {
            throw ObservationChanged("desktop layout changed during capture")
        }
        let frontmost = NSWorkspace.shared.frontmostApplication
        let rawWindows =
            CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
            as? [[String: Any]]
        let recipient = Self.recipient()
        var changes = [String]()
        if beforeRecipient != recipient { changes.append("foreground application changed") }
        if let beforeWindows, let rawWindows {
            if Self.surfaces(beforeWindows) != Self.surfaces(rawWindows) { changes.append("windows moved or changed") }
        } else {
            changes.append("window catalogue unavailable")
        }
        // Seeing a changing desktop is useful, especially for understanding a
        // covering popup. Retain pixels and describe the uncertainty; a
        // screenshot does not grant or withhold permission for later input.
        let inputIssue =
            changes.isEmpty
            ? nil
            : """
            Desktop changed: \(changes.joined(separator: "; ")) during capture. \
            Window catalogue describes the end of capture and may differ from the image.
            """
        let visibleWindows = Self.visibleWindows(rawWindows ?? [], geometry: geometry)
        let catalogue = try windowRows(Array(visibleWindows.prefix(256)), geometry: geometry, retainWindow: retainWindow)
        let displays: [[String: Any]] = geometry.displays.enumerated().map { index, display in
            var item: [String: Any] = [
                "name": "Display \(index + 1)", "rect": rectangle(geometry.rect(display.frame)),
                "captured": captured.contains(display.id)
            ]
            if let error = failures[display.id] { item["error"] = String(error.prefix(1024)) }
            return item
        }
        var observation: [String: Any] = [
            "canvas": ["width": geometry.width, "height": geometry.height], "displays": displays,
            "windows": catalogue.windows, "omittedWindows": max(0, visibleWindows.count - 256)
        ]
        if let frontmost {
            var app: [String: Any] = ["name": frontmost.localizedName ?? "Unknown application"]
            if let selector = applications.selector(for: frontmost) { app["selector"] = selector }
            observation["frontmost"] = app
        } else {
            observation["frontmost"] = NSNull()
        }
        var catalogueNotes = [String]()
        if let inputIssue { catalogueNotes.append(inputIssue) }
        if !permission { catalogueNotes.append("window titles may be unavailable without screen recording permission") }
        if !catalogueNotes.isEmpty { observation["catalogError"] = catalogueNotes.joined(separator: " ") }
        // Pixels and their retained mapping have one opaque identity. A
        // catalogue-only observation still has a reference but no image.
        let ref = screenshot?.id ?? UUID().uuidString
        try RequestDiagnostics.checkCancellation()
        mappings[ref] = Mapping(geometry: geometry, captured: captured)
        order.append(ref)
        let expired = NativeCapture.retirements(order, retaining: retainedCaptures)
        order.removeAll { expired.contains($0) }
        for ref in expired {
            mappings.removeValue(forKey: ref)
        }
        return [
            "desktopRef": ref, "scope": scope, "observation": observation,
            "screenshot": screenshot?.protocolValue(kind: .desktop, scope: scope) as Any? ?? NSNull()
        ]
    }
}

extension DesktopGeometry {
    var captureLayout: [[String: Any]] {
        displays.map {
            ["id": $0.id, "x": $0.frame.minX, "y": $0.frame.minY, "width": $0.frame.width,
             "height": $0.frame.height, "pixelsWide": $0.pixelsWide, "pixelsHigh": $0.pixelsHigh, "rotation": $0.rotation]
        }
    }
}
