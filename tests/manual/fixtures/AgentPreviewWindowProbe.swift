// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import CoreImage
@preconcurrency import ScreenCaptureKit

@main struct Probe {
    @MainActor static func main() async throws {
        guard let arg = CommandLine.arguments.dropFirst().first, let pid = Int32(arg) else { return }
        let rows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]] ?? []
        guard let row = rows.first(where: { ($0[kCGWindowOwnerPID as String] as? Int32) == pid }),
              let id = row[kCGWindowNumber as String] as? CGWindowID,
              let bounds = row[kCGWindowBounds as String] as? NSDictionary, let frame = CGRect(dictionaryRepresentation: bounds)
        else { print("{}"); return }
        func attribute(_ object: AXUIElement, _ key: String) -> CFTypeRef? {
            var value: CFTypeRef?
            return AXUIElementCopyAttributeValue(object, key as CFString, &value) == .success ? value : nil
        }
        let app = AXUIElementCreateApplication(pid)
        guard let window = (attribute(app, kAXWindowsAttribute) as? [AXUIElement])?.first else { print("{}"); return }
        let buttons = [kAXCloseButtonAttribute, kAXMinimizeButtonAttribute, kAXZoomButtonAttribute].map { key in
            guard let button = attribute(window, key), CFGetTypeID(button) == AXUIElementGetTypeID() else { return false }
            return attribute(unsafeDowncast(button, to: AXUIElement.self), kAXEnabledAttribute) as? Bool == true
        }
        var report: [String: Any] = ["width": Int(frame.width), "height": Int(frame.height), "buttons": buttons,
                                     "layer": row[kCGWindowLayer as String] ?? -1,
                                     "front": NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1]
        if CommandLine.arguments.contains("--pixels") {
            let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
            guard let window = content.windows.first(where: { $0.windowID == id && $0.owningApplication?.processID == pid })
            else { print("{}"); return }
            let config = SCStreamConfiguration()
            config.ignoreShadowsSingleWindow = true
            config.width = Int(frame.width)
            config.height = Int(frame.height)
            let filter = SCContentFilter(desktopIndependentWindow: window)
            let image = CIImage(cgImage: try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config))
            let context = CIContext()
            let pixels = [image.extent.maxY - 8, image.extent.midY].map { y -> [UInt8] in
                var rgba = [UInt8](repeating: 0, count: 4)
                context.render(image, toBitmap: &rgba, rowBytes: 4,
                               bounds: .init(x: image.extent.midX, y: y, width: 1, height: 1),
                               format: .RGBA8, colorSpace: CGColorSpace(name: CGColorSpace.sRGB))
                return rgba
            }
            report["pixels"] = pixels
        }
        print(String(decoding: try JSONSerialization.data(withJSONObject: report), as: UTF8.self))
    }
}
