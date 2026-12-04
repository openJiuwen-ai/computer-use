// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreGraphics

let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let title = CommandLine.arguments[2]

func foreground() -> [Int] {
    let pid = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
    let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
        as? [[String: Any]] ?? []
    let window = windows.first { info in
        info[kCGWindowOwnerPID as String] as? Int == Int(pid) && info[kCGWindowLayer as String] as? Int == 0
    }
    return [Int(pid), window?[kCGWindowNumber as String] as? Int ?? -1]
}

final class Probe: NSObject, NSApplicationDelegate {
    var window: NSWindow?
    var count = 0
    var frontHistory: [[Int]] = []
    var activationEvents: [Int] = []
    var observer: NSObjectProtocol?

    func applicationDidFinishLaunching(_ notification: Notification) {
        observer = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
        ) { [weak self] note in
            if let application = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication {
                self?.activationEvents.append(Int(application.processIdentifier))
            }
        }
        sample()
        Timer.scheduledTimer(withTimeInterval: 0.025, repeats: true) { [weak self] _ in self?.sample() }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        count += 1
        if window == nil {
            let result = NSWindow(contentRect: NSRect(x: 80, y: 80, width: 320, height: 120),
                                  styleMask: [.titled, .closable], backing: .buffered, defer: false)
            result.title = title
            result.isReleasedWhenClosed = false
            result.contentView = NSTextField(labelWithString: title)
            result.orderBack(nil)
            window = result
        }
        sample()
        return false
    }

    func applicationShouldOpenUntitledFile(_ sender: NSApplication) -> Bool { false }

    func sample() {
        let front = foreground()
        if frontHistory.last != front { frontHistory.append(front) }
        let value: [String: Any] = [
            "pid": Int(getpid()), "reopens": count, "window": window?.windowNumber ?? -1,
            "visible": window?.isVisible ?? false, "frontHistory": frontHistory, "activationEvents": activationEvents,
            "frontChanged": frontHistory.count > 1 || activationEvents.contains { $0 != frontHistory.first?.first },
            "inFront": front.first == Int(getpid()), "title": window?.title ?? "",
        ]
        if let data = try? JSONSerialization.data(withJSONObject: value) {
            try? data.write(to: output.appendingPathComponent("state.json"), options: .atomic)
        }
        if FileManager.default.fileExists(atPath: output.appendingPathComponent("stop").path) { NSApp.terminate(nil) }
    }
}

let app = NSApplication.shared
let probe = Probe()
app.delegate = probe
app.run()
