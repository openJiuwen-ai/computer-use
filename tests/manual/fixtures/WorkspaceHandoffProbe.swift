// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

func emit(_ value: [String: Any]) {
    let data = try! JSONSerialization.data(withJSONObject: value, options: .sortedKeys)
    FileHandle.standardOutput.write(data + Data([10]))
}

func foreground() -> (pid: pid_t, window: CGWindowID) {
    guard let app = NSWorkspace.shared.frontmostApplication else { return (0, 0) }
    var focused: CFTypeRef?
    var window: CGWindowID = 0
    typealias WindowID = @convention(c) (AXUIElement, UnsafeMutablePointer<CGWindowID>) -> AXError
    if AXUIElementCopyAttributeValue(AXUIElementCreateApplication(app.processIdentifier),
                                     kAXFocusedWindowAttribute as CFString, &focused) == .success,
       let focused, CFGetTypeID(focused) == AXUIElementGetTypeID(),
       let address = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "_AXUIElementGetWindow") {
        _ = unsafeBitCast(address, to: WindowID.self)(unsafeDowncast(focused, to: AXUIElement.self), &window)
    }
    return (app.processIdentifier, window)
}

let args = CommandLine.arguments
if args[1] == "current" {
    let front = foreground()
    emit(["pid": front.pid, "window": front.window])
    exit(0)
}
if args[1] == "activate-owned" {
    let url = URL(fileURLWithPath: args[6]).standardizedFileURL
    guard let expected = Int32(args[2]), let window = UInt32(args[3]), window > 0,
          let recipient = Int32(args[4]), let dest = NSRunningApplication(processIdentifier: recipient),
          dest.bundleIdentifier == args[5], args[5].hasPrefix("local.computer-use.handoff-"),
          dest.bundleURL?.standardizedFileURL == url, foreground() == (expected, window) else { exit(2) }
    let config = NSWorkspace.OpenConfiguration()
    config.activates = true
    config.createsNewApplicationInstance = false
    NSWorkspace.shared.openApplication(at: url, configuration: config) { app, error in
        emit(["time": Date().timeIntervalSince1970, "returnedPID": app?.processIdentifier ?? -1,
              "error": error?.localizedDescription ?? ""])
        exit(error == nil && app?.processIdentifier == recipient ? 0 : 3)
    }
    RunLoop.current.run(until: Date().addingTimeInterval(4))
    exit(4)
}

let root = URL(fileURLWithPath: args[1], isDirectory: true)
let app = NSApplication.shared
app.setActivationPolicy(.regular)
let scenario = args.dropFirst(3).first
let earlyResponse = scenario == "focus-before-form"
let lateForm = scenario == "late-form" || earlyResponse
let titleMode = lateForm ? nil : scenario
let anchor = args[2] == "anchor"
let warmTitle = !anchor && titleMode?.hasPrefix("sibling-") == true
let sibling = root.deletingLastPathComponent().appendingPathComponent(anchor ? "target" : "anchor")
    .appendingPathComponent("WorkspaceHandoffProbe.app").standardizedFileURL
let visit = root.deletingLastPathComponent().appendingPathComponent("title-visit")
var original: NSRunningApplication?
var visited = false, returnedToAnchor = false
func deliveryState() -> [String: Any] {
    ["active": app.isActive, "frontPID": NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1]
}
final class ProbeWindow: NSWindow {
    var contentDowns = 0, titleDowns = 0, replacementActions = 0
    var contentDelivery = [[String: Any]]()
    @objc func pressedReplacement(_ sender: NSButton) { replacementActions += 1 }
    override func sendEvent(_ event: NSEvent) {
        if titleMode == "sibling-key", event.type == .keyDown { contentDelivery.append(deliveryState()) }
        if titleMode != nil, event.type == .leftMouseDown, let content = contentView {
            if event.locationInWindow.y < content.bounds.maxY {
                contentDelivery.append(deliveryState())
                contentDowns += 1
            } else {
                titleDowns += 1
                if !anchor, titleDowns == 1, let front = NSWorkspace.shared.frontmostApplication,
                   front.bundleURL?.standardizedFileURL == sibling {
                    original = front
                    try! String(getpid()).write(to: visit, atomically: true, encoding: .utf8)
                    app.yieldActivation(to: front)
                    // Let the owned anchor's workspace request land during this preparation event.
                    let deadline = ProcessInfo.processInfo.systemUptime + 0.03
                    while NSWorkspace.shared.frontmostApplication?.processIdentifier != getpid(),
                          ProcessInfo.processInfo.systemUptime < deadline { usleep(1000) }
                }
            }
        }
        super.sendEvent(event)
    }
}
let window = ProbeWindow(contentRect: NSRect(x: anchor ? 100 : 490, y: 320, width: 310, height: 130),
                      styleMask: [.titled, .closable], backing: .buffered, defer: false)
window.title = "CUA Workspace Handoff — " + args[2]
var notifications = [[String: Any]]()
let center = NotificationCenter.default
for (name, label) in [(NSApplication.didBecomeActiveNotification, "becameActive"),
                      (NSApplication.didResignActiveNotification, "resigned")] {
    _ = center.addObserver(forName: name, object: app, queue: .main) { _ in
        notifications.append(["event": label, "time": Date().timeIntervalSince1970])
    }
}

final class Table: NSTableView, NSTableViewDelegate, NSTableViewDataSource {
    var selections = [Int](), downs = [Int]()
    func numberOfRows(in tableView: NSTableView) -> Int { 2 }
    func tableView(_ tableView: NSTableView, viewFor column: NSTableColumn?, row: Int) -> NSView? {
        NSTextField(labelWithString: row == 0 ? "Protected row" : "Select this test row")
    }
    func tableViewSelectionDidChange(_ notification: Notification) {
        if selectedRow >= 0 { selections.append(selectedRow) }
    }
    override func mouseDown(with event: NSEvent) {
        downs.append(row(at: convert(event.locationInWindow, from: nil)))
        super.mouseDown(with: event)
    }
}
let table = Table(frame: NSRect(x: 12, y: 12, width: 285, height: 98))
let replacement = NSButton(frame: table.frame)
let column = NSTableColumn(identifier: NSUserInterfaceItemIdentifier("row"))
column.width = 280
table.addTableColumn(column)
table.headerView = nil
table.rowHeight = 37
table.dataSource = table
table.delegate = table
table.reloadData()
window.contentView?.addSubview(table)
let entry = NSTextField(frame: NSRect(x: 10, y: 2, width: 240, height: 26))
if titleMode != nil, !anchor {
    if titleMode == "sibling-key" {
        window.contentView?.addSubview(entry)
        window.initialFirstResponder = entry
    } else {
        window.initialFirstResponder = table
    }
    _ = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification,
                                                         object: nil, queue: .main) { notification in
        guard let original, let next = notification.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
        else { return }
        if next.processIdentifier == getpid() {
            visited = true
            app.yieldActivation(to: original)
            return
        }
        // Use the real workspace return so the fixture also exercises
        // replacement when local activity was continuous. Never repair it here.
        guard visited, !returnedToAnchor, next.processIdentifier == original.processIdentifier else { return }
        returnedToAnchor = true
        if titleMode == "replace" || titleMode == "sibling-replace" {
            replacement.title = "Replacement receiver"
            replacement.target = window
            replacement.action = #selector(ProbeWindow.pressedReplacement(_:))
            window.contentView?.replaceSubview(table, with: replacement)
            window.makeFirstResponder(replacement)
        }
    }
}
// A persistent new window can take the real foreground after mouseUp and
// after the native click has replied, while the SDK is reading its result.
final class LateFormOpener: NSView {
    var inputs = [[String: Any]]()
    var resultWindow: NSWindow?
    var openedAt: Double?

    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) { record("down", event) }
    override func mouseUp(with event: NSEvent) {
        record("up", event)
        guard !anchor, inputs.count == 2 else { return }
        if earlyResponse {
            setAccessibilityLabel("Early action reply")
            NSAccessibility.post(element: self, notification: .focusedUIElementChanged)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(earlyResponse ? 225 : 175)) {
            let form = NSWindow(contentRect: NSRect(x: 410, y: 390, width: 260, height: 130),
                                styleMask: [.titled, .closable], backing: .buffered, defer: false)
            self.resultWindow = form
            if earlyResponse { self.setAccessibilityLabel("Late opener warning") }
            form.title = "Owned delayed result"
            form.makeKeyAndOrderFront(nil)
            self.openedAt = Date().timeIntervalSince1970
            let config = NSWorkspace.OpenConfiguration()
            config.activates = true
            config.createsNewApplicationInstance = false
            NSWorkspace.shared.openApplication(at: Bundle.main.bundleURL, configuration: config) { _, _ in }
        }
    }
    private func record(_ kind: String, _ event: NSEvent) {
        var input = deliveryState()
        input["event"] = kind
        input["window"] = event.windowNumber
        input["time"] = Date().timeIntervalSince1970
        inputs.append(input)
    }
}
let opener = lateForm ? LateFormOpener(frame: window.contentView!.bounds) : nil
if let opener {
    opener.wantsLayer = true
    opener.layer?.backgroundColor = NSColor.systemBlue.cgColor
    opener.setAccessibilityElement(true)
    opener.setAccessibilityRole(.group)
    window.contentView = opener
}
window.orderBack(nil)
// The first real SDK key prepares this sibling. Switching back to the
// original document must work without another application notification.
let siblingField = NSTextField(frame: NSRect(x: 10, y: 55, width: 180, height: 26))
let siblingWindow: NSWindow? = warmTitle ? NSWindow(
    contentRect: NSRect(x: 70, y: 530, width: 306, height: 128),
    styleMask: [.titled, .closable], backing: .buffered, defer: false) : nil
siblingWindow?.title = "CUA Second document"
siblingWindow?.contentView?.addSubview(siblingField)
siblingWindow?.initialFirstResponder = siblingField
siblingWindow?.orderFront(nil)
let expiry = Date().addingTimeInterval(100)
let timer = Timer(timeInterval: titleMode != nil && anchor ? 0.004 : 0.025, repeats: true) { _ in
    if titleMode != nil, anchor, let text = try? String(contentsOf: visit, encoding: .utf8) {
        try? FileManager.default.removeItem(at: visit)
        if NSWorkspace.shared.frontmostApplication?.processIdentifier == getpid(), let pid = Int32(text),
           NSRunningApplication(processIdentifier: pid)?.bundleURL?.standardizedFileURL == sibling {
            let config = NSWorkspace.OpenConfiguration()
            config.activates = true
            config.createsNewApplicationInstance = false
            NSWorkspace.shared.openApplication(at: sibling, configuration: config) { _, _ in }
        }
    }
    var state: [String: Any] = ["pid": getpid(), "window": window.windowNumber, "time": Date().timeIntervalSince1970,
        "front": NSWorkspace.shared.frontmostApplication?.processIdentifier == getpid(), "active": app.isActive,
        "key": window.isKeyWindow, "selected": table.selectedRow, "downs": table.downs, "selections": table.selections,
        "notifications": notifications, "contentDowns": window.contentDowns, "titleDowns": window.titleDowns,
        "returnedToAnchor": returnedToAnchor, "contentDelivery": window.contentDelivery,
        "replacement": replacement.window === window, "replacementActions": window.replacementActions]
    if let siblingWindow {
        state["siblingKey"] = siblingWindow.isKeyWindow
        state["siblingText"] = siblingField.stringValue
        state["originalText"] = entry.stringValue
    }
    if let opener {
        state["businessEvents"] = opener.inputs
        state["resultWindow"] = opener.resultWindow?.windowNumber
        state["resultVisible"] = opener.resultWindow?.isVisible ?? false
        state["openedAt"] = opener.openedAt
    }
    try! JSONSerialization.data(withJSONObject: state).write(to: root.appendingPathComponent("state.json"), options: .atomic)
    if Date() > expiry || FileManager.default.fileExists(atPath: root.appendingPathComponent("stop").path) { app.terminate(nil) }
}
RunLoop.main.add(timer, forMode: .common)
app.run()
