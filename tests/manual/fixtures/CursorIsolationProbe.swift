// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Security

// This fixture accepts clicks only in a separate, logged-in graphical desktop.
guard CommandLine.arguments.count == 2, let session = CGSessionCopyCurrentDictionary() as? [String: Any],
      session[kCGSessionUserIDKey] as? uid_t == getuid(), session[kCGSessionOnConsoleKey] as? Bool == false,
      session[kCGSessionLoginDoneKey] as? Bool == true else { exit(2) }
let evidence = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
var audit = SecuritySessionId(), attributes = SessionAttributeBits()
guard SessionGetInfo(callerSecuritySession, &audit, &attributes) == errSecSuccess,
      attributes.contains(.sessionHasGraphicAccess) else { exit(2) }

func record(_ values: [String: Any]) {
    var row = values
    row["uptime"] = ProcessInfo.processInfo.systemUptime
    let url = evidence.appendingPathComponent("cursor-events.jsonl")
    if !FileManager.default.fileExists(atPath: url.path) {
        FileManager.default.createFile(atPath: url.path, contents: nil)
    }
    let handle = try! FileHandle(forWritingTo: url)
    defer { try? handle.close() }
    try! handle.seekToEnd()
    try! handle.write(contentsOf: JSONSerialization.data(withJSONObject: row) + Data([10]))
}

class Delegate: NSObject, NSApplicationDelegate {
    let window = NSWindow(contentRect: NSRect(x: 200, y: 180, width: 590, height: 245),
                          styleMask: [.titled, .closable], backing: .buffered, defer: false)

    func applicationDidFinishLaunching(_ notification: Notification) {
        window.title = "B cursor isolation probe"
        for (title, origin) in [("Left", NSPoint(x: 32, y: 36)), ("Right", NSPoint(x: 412, y: 160))] {
            let button = NSButton(title: title, target: self, action: #selector(clicked(_:)))
            button.frame = NSRect(origin: origin, size: NSSize(width: 142, height: 44))
            button.setAccessibilityIdentifier("probe-" + title.lowercased())
            window.contentView?.addSubview(button)
        }
        window.makeKeyAndOrderFront(nil)
        record(["kind": "ready", "uid": getuid(), "audit": audit, "pid": getpid()])
        _ = Timer.scheduledTimer(withTimeInterval: 180, repeats: false) { _ in NSApp.terminate(nil) }
    }

    @objc func clicked(_ sender: NSButton) {
        guard let event = NSApp.currentEvent?.cgEvent else { return }
        record(["kind": "click", "button": sender.title, "x": event.location.x, "y": event.location.y,
                "active": NSApp.isActive && window.isKeyWindow])
    }
}

let app = NSApplication.shared, delegate = Delegate()
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
