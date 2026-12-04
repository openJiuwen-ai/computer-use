// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

let args = CommandLine.arguments
if args[1] == "--front" {
    print(NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1)
    exit(0)
}
if args[1] == "--restore", let pid = Int32(args[2]) {
    _ = NSRunningApplication(processIdentifier: pid)?.activate(options: [])
    exit(0)
}
let dir = URL(fileURLWithPath: args[1])
let app = NSApplication.shared
app.setActivationPolicy(.regular)

final class Receiver: NSWindow {
    var downs = 0, ups = 0, actions = 0
    var keyAtDown = false
    override func sendEvent(_ event: NSEvent) {
        if event.type == .leftMouseDown { downs += 1; keyAtDown = isKeyWindow }
        if event.type == .leftMouseUp { ups += 1 }
        super.sendEvent(event)
    }
    @objc func clicked() { actions += 1 }
}
final class CountingButton: NSButton {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { false }
}
let display = NSScreen.main!.visibleFrame
let rect = NSRect(x: display.midX - 155, y: display.midY - 90, width: 310, height: 180)
var windows = [String: Receiver]()
var previewPID: Int32?
var previewWindow: Int?
for name in args.dropFirst(2) {
    let window = Receiver(contentRect: rect, styleMask: [.titled, .closable], backing: .buffered, defer: false)
    window.title = name
    window.isReleasedWhenClosed = false
    let button = CountingButton(title: "Count click", target: window, action: #selector(Receiver.clicked))
    button.frame = NSRect(x: 55, y: 45, width: 200, height: 85)
    window.contentView!.addSubview(button)
    window.orderBack(nil)
    windows[name] = window
}
_ = Timer.scheduledTimer(withTimeInterval: 0.02, repeats: true) { _ in
    let command = dir.appendingPathComponent("command")
    if let text = try? String(contentsOf: command, encoding: .utf8) {
        try? FileManager.default.removeItem(at: command)
        let parts = text.components(separatedBy: " ")
        if parts[0] == "stop" { exit(0) }
        if parts.count == 2, parts[0] == "under" { previewPID = Int32(parts[1]) }
        else if parts.count == 2, let window = windows[parts[1]] {
            if parts[0] == "close" { window.close() }
            else {
                if parts[0] == "home" { window.setFrameOrigin(rect.origin) }
                if parts[0] == "beside" { window.setFrameOrigin(.init(x: rect.minX + 220, y: rect.minY)) }
                window.level = parts[0] == "float" ? .floating : .normal
                window.makeKeyAndOrderFront(nil)
            }
        }
    }
    if let pid = previewPID, let target = windows["target"],
       let rows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]],
       let row = rows.first(where: { ($0[kCGWindowOwnerPID as String] as? Int32) == pid
           && ($0[kCGWindowLayer as String] as? Int) == Int(NSWindow.Level.normal.rawValue) }),
       let bounds = row[kCGWindowBounds as String] as? NSDictionary, let preview = CGRect(dictionaryRepresentation: bounds) {
        target.setFrameOrigin(.init(x: preview.midX - target.frame.width / 2,
                                    y: NSScreen.screens[0].frame.maxY - preview.midY - target.frame.height / 2))
        previewWindow = row[kCGWindowNumber as String] as? Int
        previewPID = nil
    }
    let front = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
    let previewCenterHit = previewWindow.flatMap { _ in windows["target"].map { w in
        NSWindow.windowNumber(at: .init(x: w.frame.midX, y: w.frame.midY), belowWindowWithWindowNumber: 0)
    } }
    let state: [String: Any] = ["pid": getpid(), "front": front, "previewWindow": previewWindow ?? -1,
                                "previewCenterHit": previewCenterHit ?? -1, "windows": windows.mapValues { w in
        ["id": w.windowNumber, "visible": w.isVisible, "key": w.isKeyWindow,
         "screenCenter": [w.frame.midX, NSScreen.screens[0].frame.maxY - w.frame.midY],
         "downs": w.downs, "ups": w.ups, "actions": w.actions, "keyAtDown": w.keyAtDown] as [String: Any]
    }]
    try! JSONSerialization.data(withJSONObject: state).write(to: dir.appendingPathComponent("state.json"), options: .atomic)
}
app.run()
