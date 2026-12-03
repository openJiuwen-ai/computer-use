// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

final class Button: NSAccessibilityElement {
    var count = 0

    init(in app: NSApplication) {
        super.init()
        setAccessibilityRole(.button)
        setAccessibilityTitle("Windowless action")
        setAccessibilityEnabled(true)
        setAccessibilityParent(app)
    }

    override func accessibilityPerformPress() -> Bool {
        count += 1
        return true
    }

    override func isAccessibilitySelectorAllowed(_ selector: Selector) -> Bool {
        selector == #selector(accessibilityPerformPress) || super.isAccessibilitySelectorAllowed(selector)
    }
}

let folder = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let original = Button(in: app), replacement = Button(in: app)
app.setAccessibilityChildren([original])
let initialFront = NSWorkspace.shared.frontmostApplication?.processIdentifier
var replaced = false
let timer = Timer.scheduledTimer(withTimeInterval: 0.025, repeats: true) { _ in
    if FileManager.default.fileExists(atPath: folder.appendingPathComponent("stop").path) { app.terminate(nil) }
    if !replaced, FileManager.default.fileExists(atPath: folder.appendingPathComponent("replace").path) {
        app.setAccessibilityChildren([replacement])
        replaced = true
    }
    let state: [String: Any] = [
        "front": NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1, "windows": app.windows.count,
        "original": original.count, "replacement": replacement.count, "replaced": replaced,
        "frontChanged": initialFront != NSWorkspace.shared.frontmostApplication?.processIdentifier, "inFront": false
    ]
    try? JSONSerialization.data(withJSONObject: state).write(to: folder.appendingPathComponent("state.json"), options: .atomic)
}
app.run()
