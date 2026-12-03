// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Darwin

let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let later = CommandLine.arguments.contains("--return-before-tracking")
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let choices = NSMenu(title: "Delayed press choices")
let itemTitle = "Timed press choice"
let label = "Open timed choices"
let view = NSTextField(labelWithString: "Menu presentation witness")
view.frame = NSRect(x: 0, y: 0, width: 190, height: 24)
let custom = NSMenuItem()
custom.view = view
choices.addItem(withTitle: itemTitle, action: nil, keyEquivalent: "")
choices.addItem(custom)
var log = [[String: Any]]()
func record(_ name: String) {
    log.append(["event": name, "ns": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)])
}
var tracking = false
let originalFront = NSWorkspace.shared.frontmostApplication?.processIdentifier
var frontChanged = false
let stop = directory.appendingPathComponent("stop")
let expiry = ProcessInfo.processInfo.systemUptime + 65
final class Window: NSWindow { override var canBecomeKey: Bool { false } }
let window = Window(contentRect: NSRect(x: 130, y: 110, width: 245, height: 85), styleMask: [.titled],
                    backing: .buffered, defer: false)
window.title = "AX press menu fixture"

func sample() {
    let foreground = NSWorkspace.shared.frontmostApplication?.processIdentifier
    if foreground != originalFront { frontChanged = true }
    let state: [String: Any] = ["events": log, "pid": getpid(), "tracking": tracking,
                                "customMenuItemWindowVisible": view.window?.isVisible == true,
                                "originalForeground": originalFront as Any? ?? NSNull(),
                                "foreground": foreground as Any? ?? NSNull(), "frontChanged": frontChanged,
                                "sampleNs": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)]
    if let data = try? JSONSerialization.data(withJSONObject: state) {
        try? data.write(to: directory.appendingPathComponent("state.json"), options: .atomic)
    }
}

final class Button: NSButton {
    func present() {
        record("presentationRequest")
        sample()
        guard !tracking else { return }
        _ = choices.popUp(positioning: nil, at: NSPoint(x: 4, y: 0), in: self)
        record("menuPresentationReturned")
        sample()
    }

    override func accessibilityPerformPress() -> Bool {
        record("axPressEntered")
        if later { DispatchQueue.main.async { self.present() } }
        else { present() }  // Keep the AX handler pending until this menu is dismissed.
        record("axPressReturned")
        sample()
        return true
    }

    override func mouseDown(with event: NSEvent) {
        record("buttonMouseDown")
        super.mouseDown(with: event)
    }
    @objc func ordinaryAction(_ sender: Any?) {
        record("buttonAction")
        present()
    }
}

let button = Button(title: label, target: nil, action: nil)
button.target = button
button.action = #selector(Button.ordinaryAction(_:))
button.frame = NSRect(x: 18, y: 20, width: 207, height: 40)
window.contentView?.addSubview(button)
let center = NotificationCenter.default
_ = center.addObserver(forName: NSMenu.didBeginTrackingNotification, object: choices, queue: .main) { _ in
    tracking = true
    record("menuBegan")
    sample()
}
_ = center.addObserver(forName: NSMenu.didEndTrackingNotification, object: choices, queue: .main) { _ in
    tracking = false
    record("menuEnded")
    sample()
}
_ = NSWorkspace.shared.notificationCenter.addObserver(
    forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
) { note in
    if let next = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication,
       next.processIdentifier != originalFront { frontChanged = true }
}
window.orderBack(nil)
let timer = Timer(timeInterval: 0.03, repeats: true) { _ in
    sample()
    if FileManager.default.fileExists(atPath: stop.path) || ProcessInfo.processInfo.systemUptime > expiry {
        if tracking { choices.cancelTracking() }
        else { app.terminate(nil) }
    }
}
RunLoop.main.add(timer, forMode: .common)
RunLoop.main.add(timer, forMode: .eventTracking)
app.run()
