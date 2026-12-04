// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

enum PlacementError: Error { case usage, screen, fixture, window, frame, position(AXError), moveDidNotSettle }

func rect(_ value: CGRect) -> [CGFloat] { [value.minX, value.minY, value.width, value.height] }

struct Display {
    let id: CGDirectDisplayID
    let frame: CGRect
    let scale: CGFloat
    init?(_ screen: NSScreen) {
        guard let number = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else {
            return nil
        }
        id = number.uint32Value
        frame = CGDisplayBounds(id)
        scale = screen.backingScaleFactor
    }
    var json: [String: Any] { ["id": id, "quartzFrame": rect(frame), "backingScale": scale] }
}

func attribute(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success ? value : nil
}

func place(_ args: [String]) throws -> [String: Any] {
    let displays = NSScreen.screens.compactMap(Display.init)
    if args == ["--displays"] { return ["displays": displays.map(\.json)] }
    guard args.count == 5, let pid = pid_t(args[1]), let number = CGWindowID(args[2]),
          let app = NSRunningApplication(processIdentifier: pid),
          app.bundleURL?.resolvingSymlinksInPath() == URL(fileURLWithPath: args[0]).resolvingSymlinksInPath(),
          app.bundleIdentifier == "local.computer-use.background-pointer-probe"
    else { throw PlacementError.fixture }
    let title = args[3]
    func frame() throws -> CGRect {
        guard let rows = CGWindowListCopyWindowInfo(.optionIncludingWindow, number) as? [[String: Any]],
              let row = rows.first, row[kCGWindowOwnerPID as String] as? pid_t == pid,
              row[kCGWindowNumber as String] as? CGWindowID == number, row[kCGWindowName as String] as? String == title,
              let bounds = row[kCGWindowBounds as String] as? NSDictionary,
              let frame = CGRect(dictionaryRepresentation: bounds as CFDictionary) else { throw PlacementError.frame }
        return frame
    }
    let before = try frame()
    if args[4] != "read" {
        let screen: Display?
        switch args[4] {
        case "primary": screen = displays.first { $0.id == CGMainDisplayID() }
        case "negative": screen = displays.first { $0.frame.maxX <= 0 && $0.id != CGMainDisplayID() }
        default:
            guard let id = CGDirectDisplayID(args[4]) else { throw PlacementError.usage }
            screen = displays.first { $0.id == id }
        }
        guard let screen else { throw PlacementError.screen }
        // Keep the complete original window within the requested display, away from its edges.
        var whereTo = CGPoint(x: round(screen.frame.midX - before.width / 2),
                              y: round(screen.frame.maxY - before.height - 100))
        let destination = CGRect(origin: whereTo, size: before.size)
        guard screen.frame.contains(destination) else { throw PlacementError.screen }
        let appAX = AXUIElementCreateApplication(pid)
        guard let windows = attribute(appAX, kAXWindowsAttribute) as? [AXUIElement] else { throw PlacementError.window }
        let matches = windows.filter { attribute($0, kAXTitleAttribute) as? String == title }
        guard matches.count == 1, let point = AXValueCreate(.cgPoint, &whereTo) else { throw PlacementError.window }
        let status = AXUIElementSetAttributeValue(matches[0], kAXPositionAttribute as CFString, point)
        guard status == .success else { throw PlacementError.position(status) }
        let until = ProcessInfo.processInfo.systemUptime + 2
        while try frame() != destination {
            guard ProcessInfo.processInfo.systemUptime < until else { throw PlacementError.moveDidNotSettle }
            Thread.sleep(forTimeInterval: 0.02)
        }
    }
    let current = try frame()
    guard let screen = displays.first(where: { $0.frame.contains(current) }) else { throw PlacementError.screen }
    return ["wid": number, "pid": pid, "before": rect(before), "frame": rect(current), "display": screen.json]
}

do {
    let sample = try place(Array(CommandLine.arguments.dropFirst()))
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: sample, options: [.sortedKeys]))
} catch {
    FileHandle.standardError.write(Data("Owned window placement failed: \(error)\n".utf8))
    exit(1)
}
