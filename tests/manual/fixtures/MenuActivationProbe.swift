// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

// A multi-window provider publishes its responder only when locally active.
final class ProbeApplication: NSApplication {
    override var accessibilityFocusedUIElement: Any? { isActive ? super.accessibilityFocusedUIElement : nil }
}

let folder = URL(fileURLWithPath: CommandLine.arguments[1])
let mode = CommandLine.arguments[2]
let app = ProbeApplication.shared
app.setActivationPolicy(.regular)
let bar = NSMenu()
bar.addItem(withTitle: "App", action: nil, keyEquivalent: "").submenu = NSMenu(title: "App")
let branch = bar.addItem(withTitle: "Commands", action: nil, keyEquivalent: "")

final class Receiver: NSObject, NSApplicationDelegate {
    var calls = [String]()
    var activations = 0

    @objc func invoke(_ sender: NSMenuItem) { calls.append(sender.representedObject as! String) }

    func menu(rebuilt: Bool) -> NSMenu {
        let parent = NSMenu(title: "Commands")
        let menu = ["nested", "ancestor-identifier"].contains(mode) ? NSMenu(title: "Group") : parent
        if menu !== parent {
            let group = parent.addItem(withTitle: "Group", action: nil, keyEquivalent: "")
            group.submenu = menu
            if mode == "ancestor-identifier" { group.setAccessibilityIdentifier("before-menu-preparation") }
        }
        menu.autoenablesItems = false
        func add(_ title: String, _ callback: String, _ key: String) {
            let item = menu.addItem(withTitle: title, action: #selector(invoke(_:)), keyEquivalent: key)
            item.representedObject = callback
            item.target = self
            item.isEnabled = !rebuilt || mode != "disabled"
            if mode == "identifier" || mode == "leaf-identifier" {
                item.setAccessibilityIdentifier(rebuilt ? "different-id" : "original-id")
            }
            if mode == "reused-id" { item.setAccessibilityIdentifier(callback == "wrong" ? "b" : "a") }
            if rebuilt && mode == "modifier" { item.keyEquivalentModifierMask = [.command, .shift] }
            if mode == "no-shortcut" { item.keyEquivalent = "" }
        }
        // A different command takes the same ordinal in the new menu.
        if rebuilt { add("Other", "wrong", "o") }
        if rebuilt && mode == "reused-rotate" { add("Third", "wrong", "t") }
        if rebuilt && mode == "other-shortcut" { add("Execute Probe", "wrong", "n") }
        if !rebuilt || !mode.hasSuffix("removed") {
            add("Execute Probe", rebuilt ? "new" : "old", rebuilt && mode == "changed" ? "x" : "p")
        }
        if !rebuilt && (mode == "reused-swap" || mode == "reused-rotate") { add("Other", "wrong", "o") }
        if mode == "reused-rotate" {
            if !rebuilt { add("Third", "wrong", "t") }
            add("Stable", "stable", "s")
        }
        if (rebuilt && mode.hasSuffix("duplicate")) || (!rebuilt && mode == "old-twin") {
            add("Execute Probe", "duplicate", "p")
        }
        return parent
    }

    func applicationDidBecomeActive(_ notification: Notification) {
        activations += 1
        guard mode != "intact" else { return }
        if mode == "ancestor-identifier" || mode == "leaf-identifier" {
            // The first item is either the Group opener or the command itself. All AX objects stay put.
            branch.submenu!.items[0].setAccessibilityIdentifier("after-menu-preparation")
            return
        }
        let replacement = menu(rebuilt: true)
        if mode.hasPrefix("reused") {
            // AppKit can reuse an AX handle at the same index when an NSMenu is refilled in place.
            let current = branch.submenu!
            current.removeAllItems()
            for item in replacement.items {
                replacement.removeItem(item)
                current.addItem(item)
            }
        } else {
            branch.submenu = replacement
        }
    }
}

let receiver = Receiver()
let windows = ["MenuProbe " + folder.lastPathComponent, "Sibling"].map { title in
    let window = NSWindow(
        contentRect: NSRect(x: 15, y: 90, width: 260, height: 80), styleMask: [.titled], backing: .buffered,
        defer: false)
    window.title = title
    window.orderBack(nil)
    return window
}
windows[0].makeKey()
windows[0].makeMain()
branch.submenu = receiver.menu(rebuilt: false)
app.delegate = receiver
app.mainMenu = bar
let deadline = ProcessInfo.processInfo.systemUptime + 40
Timer.scheduledTimer(withTimeInterval: 0.04, repeats: true) { _ in
    let state: [String: Any] = [
        "calls": receiver.calls, "activations": receiver.activations,
        "front": NSWorkspace.shared.frontmostApplication?.processIdentifier == getpid()
    ]
    try! JSONSerialization.data(withJSONObject: state).write(
        to: folder.appendingPathComponent("state.json"), options: .atomic)
    if FileManager.default.fileExists(atPath: folder.appendingPathComponent("stop").path)
        || ProcessInfo.processInfo.systemUptime > deadline
    {
        exit(0)
    }
}
app.run()
