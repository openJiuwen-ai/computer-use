// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

let directory = Bundle.main.bundleURL.deletingLastPathComponent()
let app = NSApplication.shared
let limit = Date(timeIntervalSinceNow: 45)
let stateFile = directory.appendingPathComponent("state.json")
let stopFile = directory.appendingPathComponent("stop")
let window = NSWindow(contentRect: NSRect(x: 30, y: 80, width: 260, height: 120),
                      styleMask: [.titled], backing: .buffered, defer: false)
window.title = "Startup registration fixture"
window.backgroundColor = NSColor(srgbRed: 0.1, green: 0.8, blue: 0.1, alpha: 1)
window.orderBack(nil)
window.display()

var observedForeground = false
while Date() < limit && !FileManager.default.fileExists(atPath: stopFile.path) {
    // Drive the visible window without entering NSApplication.run(), which
    // finishes AppKit startup and masks the condition under test.
    _ = RunLoop.main.run(mode: .default, before: Date(timeIntervalSinceNow: 0.04))
    app.updateWindows()
    observedForeground = observedForeground || NSWorkspace.shared.frontmostApplication?.processIdentifier == getpid()
    let state: [String: Any] = [
        "pid": getpid(), "window": window.windowNumber, "visible": window.isVisible,
        "finishedLaunching": NSRunningApplication.current.isFinishedLaunching, "observedForeground": observedForeground,
    ]
    try JSONSerialization.data(withJSONObject: state, options: [.sortedKeys]).write(to: stateFile, options: .atomic)
}
