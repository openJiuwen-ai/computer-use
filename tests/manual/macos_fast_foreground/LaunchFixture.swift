// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// Each launch has an independent, observable identity. The runner can signal
/// only its own test window using files in the scratch directory.
@MainActor final class Fixture: NSObject, NSApplicationDelegate {
    private let window = NSWindow(
        contentRect: NSRect(x: 240, y: 365, width: 340, height: 140),
        styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
    private let label = NSTextField(labelWithString: "")
    private let root = Bundle.main.bundleURL.deletingLastPathComponent()
    private var generation = 0

    func applicationDidFinishLaunching(_ notification: Notification) {
        window.title = "CUA Launch Test"
        window.isReleasedWhenClosed = false
        label.frame = NSRect(x: 22, y: 62, width: 302, height: 24)
        window.contentView?.addSubview(label)
        present()
        let sentinel = root.appendingPathComponent("started-\(getpid())")
        let signal = root.appendingPathComponent("close")
        FileManager.default.createFile(atPath: sentinel.path, contents: nil)
        Timer.scheduledTimer(withTimeInterval: 0.02, repeats: true) { _ in
            MainActor.assumeIsolated {
                if !FileManager.default.fileExists(atPath: sentinel.path) {
                    NSApplication.shared.terminate(nil)
                } else if FileManager.default.fileExists(atPath: signal.path) {
                    self.window.close()
                    try? FileManager.default.removeItem(at: signal)
                }
            }
        }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows: Bool) -> Bool {
        if !hasVisibleWindows { present() }
        return false
    }

    private func present() {
        generation += 1
        label.stringValue = "FixtureReady \(getpid()) generation \(generation)"
        window.makeKeyAndOrderFront(nil)
    }
}

let application = NSApplication.shared
let fixture = Fixture()
application.delegate = fixture
application.run()
