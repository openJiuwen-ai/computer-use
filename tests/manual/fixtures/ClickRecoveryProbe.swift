// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

// Each case runs in a fresh owned application. Only this process records the business effects.
let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let mode = CommandLine.arguments[2]
let app = NSApplication.shared
let sentinel = mode == "foreground"
app.setActivationPolicy(sentinel ? .regular : .accessory)
let previousFront = NSWorkspace.shared.frontmostApplication
let window = NSWindow(contentRect: NSRect(x: 200, y: 220, width: 350, height: 175),
                      styleMask: [.titled, .closable], backing: .buffered, defer: false)
window.title = sentinel ? "Foreground input witness" : "Retained project list"
window.isReleasedWhenClosed = false
let content = window.contentView!
var rowSelections = 0, formInstances = 0, formActions = 0, childActions = 0
var actionEntries = 0, downs = 0, ups = 0, guardKeys = 0, guardClicks = 0
var guardLostFront = false
var formWindow: NSWindow?
var withdrawn: Bool { FileManager.default.fileExists(atPath: directory.appendingPathComponent("withdraw").path) }

final class Receiver: NSObject {
    @objc func useChild() { childActions += 1 }
    @objc func submitForm() { formActions += 1 }
    func selectProject() {
        rowSelections += 1
        let form = NSWindow(contentRect: NSRect(x: 300, y: 380, width: 210, height: 90),
                            styleMask: [.titled, .closable], backing: .buffered, defer: false)
        form.title = "Project details"
        form.isReleasedWhenClosed = false
        let submit = NSButton(title: "Mark reviewed", target: self, action: #selector(submitForm))
        submit.frame = NSRect(x: 15, y: 20, width: 160, height: 30)
        form.contentView!.addSubview(submit)
        form.orderBack(nil)
        formWindow = form
        formInstances += 1
    }
}
let receiver = Receiver()
final class ProjectRow: NSView {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func isAccessibilitySelectorAllowed(_ selector: Selector) -> Bool {
        if selector == #selector(NSAccessibilityProtocol.accessibilityPerformPress) { return !withdrawn }
        return super.isAccessibilitySelectorAllowed(selector)
    }
    override func accessibilityPerformPress() -> Bool {
        actionEntries += 1
        guard !withdrawn else { return false }
        if mode == "delayed" {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.7) { receiver.selectProject() }
        } else { receiver.selectProject() }
        return true
    }
    override func mouseDown(with event: NSEvent) { downs += 1 }
    override func mouseUp(with event: NSEvent) {
        ups += 1
        receiver.selectProject()
    }
}
let row = ProjectRow(frame: NSRect(x: 12, y: 25, width: 294, height: 50))
let child = NSButton(title: "Independent row action", target: receiver, action: #selector(Receiver.useChild))
let field = NSTextField(frame: NSRect(x: 15, y: 40, width: 230, height: 28))
if sentinel {
    content.addSubview(field)
    window.center()
    window.orderBack(nil)
    window.makeFirstResponder(field)
    _ = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification,
                                                          object: nil, queue: .main) { note in
        if FileManager.default.fileExists(atPath: directory.appendingPathComponent("armed").path),
           let active = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication,
           active.processIdentifier != getpid() { guardLostFront = true }
    }
    _ = NSEvent.addLocalMonitorForEvents(matching: [.keyDown, .leftMouseDown]) { event in
        if event.type == .keyDown { guardKeys += 1 } else { guardClicks += 1 }
        return event
    }
} else {
    let list = NSView(frame: NSRect(x: 12, y: 15, width: 320, height: 110))
    list.setAccessibilityElement(true)
    list.setAccessibilityRole(.list)
    list.setAccessibilityLabel("Projects")
    row.setAccessibilityElement(true)
    row.setAccessibilityRole(.row)
    row.setAccessibilityLabel("Original project")
    row.setAccessibilityEnabled(true)
    child.frame = row.bounds
    row.addSubview(child)
    row.setAccessibilityChildren([child])
    list.addSubview(row)
    list.setAccessibilityChildren([row])
    content.addSubview(list)
    window.orderBack(nil)
}

let expiry = ProcessInfo.processInfo.systemUptime + 150
func sample() {
    // The row's center always hits the independent control. Only the outside band is released.
    if !sentinel && (withdrawn || actionEntries > 0 || mode == "point") {
        child.frame = NSRect(x: 85, y: 8, width: 124, height: 34)
    }
    let center = child.convert(NSPoint(x: child.bounds.midX, y: child.bounds.midY), to: nil)
    let point = window.convertPoint(toScreen: center)
    let front = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
    let result: [String: Any] = [
        "pid": getpid(), "front": front, "window": window.windowNumber, "rowSelections": rowSelections,
        "formInstances": formInstances, "formActions": formActions, "childActions": childActions,
        "actionEntries": actionEntries, "rowDown": downs, "rowUp": ups, "exposed": child.frame.width < row.frame.width,
        "childPoint": [(point.x - window.frame.minX) / window.frame.width, (window.frame.maxY - point.y) / window.frame.height],
        "guardValue": field.stringValue, "guardKeys": guardKeys, "guardClicks": guardClicks, "lostFront": guardLostFront,
    ]
    try? JSONSerialization.data(withJSONObject: result).write(to: directory.appendingPathComponent("state.json"), options: .atomic)
    if FileManager.default.fileExists(atPath: directory.appendingPathComponent("stop").path)
        || ProcessInfo.processInfo.systemUptime > expiry {
        if sentinel, front == getpid(), let previousFront, !previousFront.isTerminated,
           previousFront.processIdentifier != getpid() {
            app.yieldActivation(to: previousFront)
            previousFront.activate(options: [])
        }
        app.terminate(nil)
    }
}
let timer = Timer.scheduledTimer(withTimeInterval: 0.04, repeats: true) { _ in sample() }
sample()
app.run()
