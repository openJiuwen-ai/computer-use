// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

// Both documents publish identically named controls. Observe target/action
// and key-window changes independently of the SDK and its return values.
let args = CommandLine.arguments
let directory = URL(fileURLWithPath: args[1], isDirectory: true)
let request = directory.appendingPathComponent("sample")
let app = NSApplication.shared
app.setActivationPolicy(.regular)
app.finishLaunching()

final class Document: NSObject, NSComboBoxDelegate {
    let window = NSWindow(
        contentRect: NSRect(x: 0, y: 0, width: 540, height: 340),
        styleMask: [.titled, .closable], backing: .buffered, defer: false)
    let zone = NSComboBox(frame: NSRect(x: 130, y: 160, width: 270, height: 34))
    let departure = NSPopUpButton(frame: NSRect(x: 130, y: 240, width: 270, height: 34), pullsDown: false)
    var choices = [Int]()
    var presses = [String]()

    init(_ title: String, offset: CGFloat) {
        super.init()
        window.title = title
        window.center()
        window.setFrameOrigin(NSPoint(x: window.frame.minX + offset, y: window.frame.minY))
        zone.numberOfVisibleItems = 5
        zone.setAccessibilityLabel("Zone")
        for i in 0..<412 {
            zone.addItem(withObjectValue: i == 0 ? "North" : i == 305 ? "Bridge" : "Port \(i)")
        }
        zone.selectItem(at: 0)
        zone.stringValue = "North"
        zone.delegate = self
        departure.setAccessibilityLabel("Departure")
        departure.addItems(withTitles: ["Dawn", "Noon", "Dusk", "Midnight"])
        departure.target = self
        departure.action = #selector(pressed)
        window.contentView?.addSubview(zone)
        window.contentView?.addSubview(departure)
    }

    func comboBoxSelectionDidChange(_ notification: Notification) {
        choices.append(zone.indexOfSelectedItem)
    }

    @objc func pressed() {
        presses.append(departure.titleOfSelectedItem ?? "")
    }

    var report: [String: Any] {
        ["key": window.isKeyWindow, "zone": zone.stringValue, "choices": choices,
         "departure": departure.titleOfSelectedItem ?? "", "presses": presses]
    }
}

let target = Document(args[2], offset: 35)
let sibling = Document("Other \(args[2])", offset: 0)
target.window.makeKeyAndOrderFront(nil)
sibling.window.makeKeyAndOrderFront(nil)
app.activate(ignoringOtherApps: true)
var armed = false
var changes = 0
var resignedAt: TimeInterval?
var awayMs: [Double] = []
let observer = NotificationCenter.default.addObserver(
    forName: NSWindow.didResignKeyNotification, object: sibling.window, queue: .main
) { _ in
    if armed {
        changes += 1
        resignedAt = ProcessInfo.processInfo.systemUptime
    }
}
let returned = NotificationCenter.default.addObserver(
    forName: NSWindow.didBecomeKeyNotification, object: sibling.window, queue: .main
) { _ in
    if let start = resignedAt {
        awayMs.append((ProcessInfo.processInfo.systemUptime - start) * 1000)
        resignedAt = nil
    }
}

let end = ProcessInfo.processInfo.systemUptime + 90
let timer = Timer(timeInterval: 0.025, repeats: true) { _ in
    if ProcessInfo.processInfo.systemUptime > end { app.terminate(nil) }
    guard FileManager.default.fileExists(atPath: request.path),
        armed || (app.isActive && sibling.window.isKeyWindow) else { return }
    try? FileManager.default.removeItem(at: request)
    let facts: [String: Any] = [
        "pid": ProcessInfo.processInfo.processIdentifier, "active": app.isActive,
        "target": target.report, "sibling": sibling.report, "siblingResigned": changes, "siblingAwayMs": awayMs,
    ]
    armed = true
    let data = try! JSONSerialization.data(withJSONObject: facts)
    try! data.write(to: directory.appendingPathComponent("state.json"), options: .atomic)
}
RunLoop.main.add(timer, forMode: .common)
RunLoop.main.add(timer, forMode: .eventTracking)
app.run()
