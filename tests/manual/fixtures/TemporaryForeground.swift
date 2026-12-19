// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// A temporary presenter stays alive as a background-only process when
/// its window loses focus. Its PID still exists but cannot be reactivated.
final class TemporaryForeground: NSObject, NSApplicationDelegate {
    private var window: NSWindow?

    func applicationDidFinishLaunching(_ notification: Notification) {
        window = NSWindow(contentRect: .init(x: 70, y: 80, width: 224, height: 140),
                          styleMask: [.titled], backing: .buffered, defer: false)
        window?.title = "Temporary foreground"
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationDidResignActive(_ notification: Notification) {
        if NSApp.setActivationPolicy(.prohibited) {
            try! Data().write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
        }
    }
}

let delegate = TemporaryForeground()
let app = NSApplication.shared
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
