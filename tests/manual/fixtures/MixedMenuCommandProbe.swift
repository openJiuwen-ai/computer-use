// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Darwin

let args = CommandLine.arguments
let name = "Original menu item"
let folder = URL(fileURLWithPath: args[1], isDirectory: true)
func requested(_ key: String) -> Bool { FileManager.default.fileExists(atPath: folder.appendingPathComponent(key).path) }

if args.count == 4, args[2] == "verify-hit" {
    // Independent guard for the optional explicit desktop control.
    let pid = Int32(args[3])!
    guard let owner = NSRunningApplication(processIdentifier: pid),
        owner.bundleURL?.standardizedFileURL.path == folder.appendingPathComponent("MixedMenuCommandProbe.app").standardizedFileURL.path,
        NSWorkspace.shared.frontmostApplication?.processIdentifier == pid,
        let cursor = CGEvent(source: nil)?.location else { exit(2) }
    var hit: AXUIElement?
    guard AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), Float(cursor.x.rounded()),
        Float(cursor.y.rounded()), &hit) == .success, let hit else { exit(3) }
    var ownerPID: pid_t = 0
    func string(_ attribute: String) -> String? {
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(hit, attribute as CFString, &value) == .success else { return nil }
        return value as? String
    }
    guard AXUIElementGetPid(hit, &ownerPID) == .success, ownerPID == pid,
        string(kAXRoleAttribute) == kAXMenuItemRole, string(kAXTitleAttribute) == name else { exit(4) }
    print(Int(cursor.x.rounded()), Int(cursor.y.rounded()))
    exit(0)
}

guard let library = dlopen(args[2], RTLD_LOCAL | RTLD_LAZY), dlsym(library, "ElectronMain") != nil else { exit(5) }
let app = NSApplication.shared
app.setActivationPolicy(.regular)
let originalFront = NSWorkspace.shared.frontmostApplication
let window = NSWindow(contentRect: NSRect(x: 65, y: 75, width: 280, height: 140),
                      styleMask: [.titled, .closable], backing: .buffered, defer: false)
window.title = "Owned menu command fixture"
window.orderBack(nil)
var calls = [[String: Any]]()
final class Handler: NSObject {
    @objc func selectItem(_ sender: NSMenuItem) {
        let source = NSApp.currentEvent?.type
        let mouse = source == .leftMouseDown || source == .leftMouseUp
        calls.append(["item": sender.title, "source": source.map { Int($0.rawValue) } ?? -1,
                      "command": !requested("sensitive") || mouse ? "menu" : "key binding"])
    }
}
let handler = Handler()
let menuBar = NSMenu()
menuBar.addItem(withTitle: "Fixture", action: nil, keyEquivalent: "").submenu = NSMenu()
let commands = NSMenu(title: "Commands")
let opener = menuBar.addItem(withTitle: "Commands", action: nil, keyEquivalent: "")
opener.submenu = commands
let item = commands.addItem(withTitle: name, action: #selector(Handler.selectItem(_:)), keyEquivalent: "k")
item.target = handler
app.mainMenu = menuBar
var presentedAt: Date?
var finished = false
var observedFronts = [pid_t]()
func record() {
    let rows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]] ?? []
    let popups = rows.filter { row in
        row[kCGWindowOwnerPID as String] as? Int32 == getpid()
            && row[kCGWindowLayer as String] as? Int == Int(CGWindowLevelForKey(.popUpMenuWindow))
    }.compactMap { $0[kCGWindowNumber as String] as? Int }
    let front = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
    if observedFronts.last != front { observedFronts.append(front) }
    let state: [String: Any] = ["pid": getpid(), "front": front, "observedFronts": observedFronts, "popups": popups,
                                "calls": calls, "finished": finished, "frontBefore": originalFront?.processIdentifier ?? -1]
    try? JSONSerialization.data(withJSONObject: state).write(to: folder.appendingPathComponent("state.json"), options: .atomic)
}
let timer = Timer.scheduledTimer(withTimeInterval: 0.025, repeats: true) { _ in
    record()
    if requested("stop") {
        if let presentedAt, !finished, Date() >= presentedAt { commands.cancelTrackingWithoutAnimation() }
        if NSWorkspace.shared.frontmostApplication?.processIdentifier == getpid() { originalFront?.activate(options: []) }
        app.terminate(nil)
    }
    if let presentedAt, !finished, Date().timeIntervalSince(presentedAt) > 3 { commands.cancelTrackingWithoutAnimation() }
    if presentedAt == nil, requested("present") {
        presentedAt = Date()
        DispatchQueue.main.async {
            let cursor = NSEvent.mouseLocation
            // Position the owned menu around the stationary pointer. The
            // independent AX hit check still precedes any desktop click.
            let spot = NSPoint(x: cursor.x - commands.size.width / 2, y: cursor.y + 12)
            _ = commands.popUp(positioning: item, at: spot, in: nil)
            finished = true
            record()
        }
    }
}
RunLoop.main.add(timer, forMode: .eventTracking)
app.run()
