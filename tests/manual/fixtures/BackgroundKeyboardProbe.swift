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

let observing = CommandLine.arguments.contains("--observation")
final class Counter: NSObject {
    var hits = 0
    @objc func tapped(_ button: NSButton) {
        hits += 1
        button.title = "Hit \(hits)"
        (button.superview as? Editor)?.backgroundColor = hits.isMultiple(of: 2) ? .red : .green
    }
}
let counter = Counter()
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
    if observing && name == "target" {
        let button = NSButton(title: "Hit 0", target: counter, action: #selector(Counter.tapped(_:)))
        button.frame = NSRect(x: 204, y: 10, width: 120, height: 32)
        editor.addSubview(button)
    }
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
let deadline = ProcessInfo.processInfo.systemUptime + (observing ? 240 : 75)
var revision = 0
func updateObservationFixture() {
    let command = output.appendingPathComponent("change")
    guard let instruction = try? String(contentsOf: command, encoding: .utf8) else { return }
    try? FileManager.default.removeItem(at: command)
    switch instruction {
    case "settle":
        // Stop the insertion point from blinking before the static-pixel check.
        _ = hosts[0].makeFirstResponder(nil)
        return
    case "rename":
        hosts[0].title = hosts[1].title
    case "move":
        let origin = hosts[0].frame.origin
        hosts[0].setFrameOrigin(NSPoint(x: origin.x + 27, y: origin.y + 11))
    case "resize":
        hosts[0].setContentSize(NSSize(width: 420, height: 140))
    case "replace":
        let old = hosts[0]
        let new = NSWindow(contentRect: old.contentRect(forFrameRect: old.frame), styleMask: [.titled, .closable],
                           backing: .buffered, defer: false)
        new.title = old.title
        new.isReleasedWhenClosed = false
        new.backgroundColor = .green
        old.close()
        new.orderBack(nil)
        hosts[0] = new
    case "paint":
        editors["target"]?.string = "revision-\(revision)"
        editors["target"]?.backgroundColor = revision.isMultiple(of: 2) ? .red : .green
        editors["target"]?.display()
    default: return
    }
    revision += 1
}
Timer.scheduledTimer(withTimeInterval: 0.04, repeats: true) { _ in
    if observing { updateObservationFixture() }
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
        if observing {
            if let button = editors["target"]?.subviews.first(where: { $0 is NSButton }) {
                let box = button.convert(button.bounds, to: nil)
                state["button"] = [box.midX, hosts[0].frame.height - box.midY]
            }
            state["editing"] = hosts[0].firstResponder === editors["target"]
            state["hits"] = counter.hits
            state["revision"] = revision
            state["windowIDs"] = hosts.map(\.windowNumber)
            if FileManager.default.fileExists(atPath: output.appendingPathComponent("diagnose").path) {
                let id = CGWindowID(hosts[0].windowNumber)
                let info = CGWindowListCopyWindowInfo(.optionIncludingWindow, id) as? [[String: Any]]
                state["onScreen"] = info?.first?[kCGWindowIsOnscreen as String] as? Bool
                state["activeSpace"] = hosts[0].isOnActiveSpace
                state["uncovered"] = hosts[0].occlusionState.contains(.visible)
                state["displayAsleep"] = CGDisplayIsAsleep(CGMainDisplayID()) != 0
            }
        }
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
