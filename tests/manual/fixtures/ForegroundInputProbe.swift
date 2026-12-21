// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

// Two overlapping documents. The SDK never reads or manipulates another application's contents.
// NSTextView runs a private selection loop. A plain view receives drag and release via NSWindow.
final class Pad: NSView {
    override func mouseDown(with event: NSEvent) {}
    override func mouseDragged(with event: NSEvent) {}
    override func mouseUp(with event: NSEvent) {}
}

// A successful accessibility setter can leave focus in the previous editor.
final class SearchField: NSSearchField {
    override func setAccessibilityFocused(_ focused: Bool) {}
}

final class Document: NSWindow {
    var presses = 0, releases = 0, drags = 0, wheels = 0, keys = 0
    let editor = NSTextView(frame: NSRect(x: 25, y: 110, width: 360, height: 60))
    let search = SearchField(frame: NSRect(x: 25, y: 177, width: 360, height: 26))
    override func sendEvent(_ event: NSEvent) {
        switch event.type {
        case .leftMouseDown: presses += 1
        case .leftMouseUp: releases += 1
        case .leftMouseDragged: drags += 1
        case .scrollWheel: wheels += 1
        case .keyDown: keys += 1
        default: break
        }
        super.sendEvent(event)
    }

    var state: [String: Any] {
        ["key": isKeyWindow, "text": editor.string, "query": search.stringValue, "keys": keys, "presses": presses,
         "releases": releases, "wheels": wheels, "drags": drags]
    }
}

let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let prefix = CommandLine.arguments[2]
let app = NSApplication.shared
app.setActivationPolicy(.regular)
let menu = NSMenu()
menu.addItem(withTitle: "Probe", action: nil, keyEquivalent: "").submenu = NSMenu()
let edit = NSMenu(title: "Edit")
menu.addItem(withTitle: "Edit", action: nil, keyEquivalent: "").submenu = edit
edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
app.mainMenu = menu
let screen = NSScreen.main!.visibleFrame
var documents = [String: Document]()
for name in ["target", "sibling"] {
    let window = Document(contentRect: NSRect(x: screen.midX - 205, y: screen.midY - 110, width: 410, height: 220),
                          styleMask: [.titled, .closable], backing: .buffered, defer: false)
    window.title = prefix + " " + name
    window.isReleasedWhenClosed = false
    window.editor.string = name
    window.editor.isRichText = false
    window.editor.setAccessibilityLabel("Probe editor")
    window.search.stringValue = "大兴机场"
    window.search.setAccessibilityLabel("Probe search")
    window.contentView!.addSubview(window.search)
    window.contentView!.addSubview(window.editor)
    window.contentView!.addSubview(Pad(frame: NSRect(x: 0, y: 0, width: 410, height: 108)))
    window.makeFirstResponder(window.editor)
    window.orderBack(nil)
    documents[name] = window
}
Timer.scheduledTimer(withTimeInterval: 0.03, repeats: true) { _ in
    if FileManager.default.fileExists(atPath: output.appendingPathComponent("stop").path) {
        app.terminate(nil)
        return
    }
    let move = output.appendingPathComponent("move")
    if FileManager.default.fileExists(atPath: move.path) {
        let document = documents["target"]!
        document.setFrameOrigin(NSPoint(x: screen.midX - 35, y: document.frame.minY))
        try? FileManager.default.removeItem(at: move)
    }
    let snapshot: [String: Any] = ["active": app.isActive, "target": documents["target"]!.state,
                                    "sibling": documents["sibling"]!.state]
    try? JSONSerialization.data(withJSONObject: snapshot).write(to: output.appendingPathComponent("state.json"),
                                                                options: .atomic)
}
app.run()
