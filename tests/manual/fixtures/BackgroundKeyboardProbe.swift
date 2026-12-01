// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

// Real NSTextView editing callbacks are the independent oracle; the fixture has no input automation.
final class Editor: NSTextView {
    private(set) var changes = [String]()
    override func didChangeText() {
        super.didChangeText()
        changes.append(string)
    }
    var model: [String: Any] {
        let selection = selectedRange()
        return ["text": string, "changes": changes, "selection": [selection.location, selection.length]]
    }
}

let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let prefix = CommandLine.arguments[2]
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let initial = NSWorkspace.shared.frontmostApplication?.processIdentifier
var frontChanged = false
let notification = NSWorkspace.shared.notificationCenter.addObserver(
    forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
) { n in
    if let activated = n.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication,
        activated.processIdentifier != initial { frontChanged = true }
}
var hosts = [NSWindow](), editors = [String: Editor]()
let screen = NSScreen.screens[0].visibleFrame
let stackedWindows = CommandLine.arguments.contains("--stacked-windows"), cover = CommandLine.arguments.contains("--cover")
for name in cover ? ["cover"] : ["target", "sibling"] {
    let offset: CGFloat = stackedWindows && name == "sibling" ? 180 : 0
    let window = NSWindow(
        contentRect: NSRect(x: screen.minX + 45 + offset, y: screen.minY + 75, width: cover ? 530 : 350, height: 125),
        styleMask: [.titled, .closable], backing: .buffered, defer: false)
    window.title = prefix + " " + name
    window.isReleasedWhenClosed = false
    let editor = Editor(frame: NSRect(origin: .zero, size: window.contentView!.bounds.size))
    editor.isRichText = false
    editor.isAutomaticTextReplacementEnabled = false
    editor.isAutomaticQuoteSubstitutionEnabled = false
    editor.isAutomaticSpellingCorrectionEnabled = false
    if stackedWindows || cover {
        editor.backgroundColor = cover ? .green : (name == "target" ? .red : .blue)
    }
    editor.setAccessibilityLabel("Keyboard editor " + name)
    editor.string = name == "target" ? "placeholder" : "unchanged sibling"
    editor.setSelectedRange(NSRange(location: 0, length: 0))
    window.contentView = editor
    window.initialFirstResponder = editor
    window.makeFirstResponder(editor)
    if cover { window.orderFrontRegardless() } else { window.orderBack(nil) }
    hosts.append(window)
    editors[name] = editor
}
// Standard AppKit key equivalents use the current responder chain, including Paste.
let menu = NSMenu()
let appItem = NSMenuItem(title: "Application", action: nil, keyEquivalent: "")
appItem.submenu = NSMenu(title: "Application")
menu.addItem(appItem)
let edit = NSMenuItem(title: "Edit", action: nil, keyEquivalent: "")
let submenu = NSMenu(title: "Edit")
submenu.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
submenu.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
edit.submenu = submenu
menu.addItem(edit)
app.mainMenu = menu
let deadline = ProcessInfo.processInfo.systemUptime + 75
Timer.scheduledTimer(withTimeInterval: 0.04, repeats: true) { _ in
    if stackedWindows {
        let reorder = output.appendingPathComponent("raise-sibling"), close = output.appendingPathComponent("close-sibling")
        if FileManager.default.fileExists(atPath: reorder.path) {
            try? FileManager.default.removeItem(at: reorder)
            hosts[1].order(.above, relativeTo: hosts[0].windowNumber)
        }
        let hide = output.appendingPathComponent("hide-all")
        if FileManager.default.fileExists(atPath: hide.path) {
            try? FileManager.default.removeItem(at: hide)
            hosts.forEach { $0.orderOut(nil) }
        }
        let move = output.appendingPathComponent("move-sibling")
        if FileManager.default.fileExists(atPath: move.path), let other = NSScreen.screens.dropFirst().first {
            try? FileManager.default.removeItem(at: move)
            hosts[1].setFrameOrigin(NSPoint(x: other.visibleFrame.maxX - 475, y: other.visibleFrame.midY))
        }
        if FileManager.default.fileExists(atPath: close.path) {
            try? FileManager.default.removeItem(at: close)
            hosts[1].close()
        }
    }
    let current = NSWorkspace.shared.frontmostApplication?.processIdentifier
    var state: [String: Any] = [
        "pid": getpid(), "frontChanged": frontChanged || current != initial, "inFront": current == getpid(),
        "keyWindow": app.keyWindow?.title ?? "", "models": editors.mapValues(\.model),
    ]
    if stackedWindows {
        state["visibleCount"] = hosts.filter(\.isVisible).count
        state["multipleDisplays"] = NSScreen.screens.count > 1
        state["rects"] = hosts.map { w in [w.frame.minX, NSScreen.screens[0].frame.maxY - w.frame.maxY,
                                            w.frame.width, w.frame.height] }
    }
    try! JSONSerialization.data(withJSONObject: state).write(to: output.appendingPathComponent("state.json"), options: .atomic)
    if FileManager.default.fileExists(atPath: output.appendingPathComponent("stop").path)
        || ProcessInfo.processInfo.systemUptime > deadline { exit(0) }
}
app.run()
