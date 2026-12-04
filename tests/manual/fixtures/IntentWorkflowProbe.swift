// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

// Window controls publish their own effects for an independent public-SDK oracle.
let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let prefix = CommandLine.arguments[2]
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let resizedImage = CommandLine.arguments.contains("--resized-image")

final class MeasuredChoice: NSButton {
    var presses = [[String: Any]]()
    override func mouseDown(with event: NSEvent) {
        let local = convert(event.locationInWindow, from: nil)
        let visible = visibleRect
        presses.append(["window": event.windowNumber, "windowPoint": [event.locationInWindow.x, event.locationInWindow.y],
                        "buttonPoint": [local.x, local.y], "insideVisibleControl": visible.contains(local),
                        "visibleWidth": visible.width, "fullWidth": bounds.width])
        super.mouseDown(with: event)
    }
}

final class Document: NSObject, NSPopoverDelegate, NSTextFieldDelegate {
    let window: NSWindow
    let name: String
    let a1 = NSTextField(), b2 = NSTextField()
    let popover = NSPopover()
    var events: [String] = []
    var measuredChoice: MeasuredChoice?

    init(_ name: String, x: CGFloat) {
        self.name = name
        let large = resizedImage && name == "target"
        window = NSWindow(contentRect: NSRect(x: x, y: large ? 35 : 165, width: large ? 2207 : 360, height: large ? 1235 : 160),
                          styleMask: [.titled, .closable], backing: .buffered, defer: false)
        super.init()
        window.title = prefix + " " + name
        window.isReleasedWhenClosed = false
        for (index, cell) in [a1, b2].enumerated() {
            cell.frame = NSRect(x: 18 + index * 165, y: 101, width: 150, height: 28)
            cell.setAccessibilityLabel(index == 0 ? "A1" : "B2")
            cell.stringValue = index == 0 ? "guard " + name : ""
            cell.target = self
            cell.action = #selector(commit(_:))
            cell.delegate = self
            window.contentView!.addSubview(cell)
        }
        let open = button("Options", #selector(showOptions(_:)), x: large ? 1853 : 15)
        window.contentView!.addSubview(open)
        window.contentView!.addSubview(button("Continue", #selector(proceed), x: 138))
        let view = NSView(frame: NSRect(x: 0, y: 0, width: 185, height: 75))
        if large {
            let clip = NSClipView(frame: NSRect(x: 18, y: 15, width: 128, height: 39))
            let document = NSView(frame: NSRect(x: 0, y: 0, width: 200, height: 39))
            let choice = MeasuredChoice(title: "Use blue", target: self, action: #selector(chooseBlue))
            choice.frame = NSRect(x: 22, y: 4, width: 154, height: 31)
            document.addSubview(choice)
            clip.documentView = document
            clip.scroll(to: NSPoint(x: 34, y: 0))
            view.addSubview(clip)
            measuredChoice = choice
        } else {
            let choice = button("Use blue", #selector(chooseBlue), x: 12)
            choice.frame.origin.y = 20
            view.addSubview(choice)
        }
        let controller = NSViewController()
        controller.view = view
        popover.contentViewController = controller
        popover.behavior = .applicationDefined
        popover.animates = false
        if name == "sibling" {
            let decoy = button("Use blue", #selector(chooseBlue), x: 240)
            window.contentView!.addSubview(decoy)
        }
        // Each window starts with A1 selected. Clicking B2 must redirect editing.
        window.initialFirstResponder = a1
        window.makeFirstResponder(a1)
        window.orderBack(nil)
    }
    func button(_ title: String, _ selector: Selector, x: CGFloat) -> NSButton {
        let control = NSButton(title: title, target: self, action: selector)
        control.frame = NSRect(x: x, y: 38, width: 112, height: 30)
        return control
    }
    func controlTextDidChange(_ notification: Notification) {
        if let field = notification.object as? NSTextField {
            events.append((field === b2 ? "B2=" : "A1=") + field.stringValue)
        }
    }
    @objc func commit(_ field: NSTextField) { events.append(field === b2 ? "commit B2" : "commit A1") }
    @objc func showOptions(_ sender: NSButton) {
        events.append("open")
        popover.show(relativeTo: sender.bounds, of: sender, preferredEdge: .maxY)
    }
    @objc func chooseBlue() { events.append("blue"); popover.performClose(nil) }
    @objc func proceed() { events.append("continue") }
    var record: [String: Any] {
        var result: [String: Any] = ["A1": a1.stringValue, "B2": b2.stringValue, "events": events, "open": popover.isShown]
        if let choice = measuredChoice {
            func frame(_ w: NSWindow) -> [CGFloat] { [w.frame.minX, w.frame.minY, w.frame.width, w.frame.height] }
            result["ownerFrame"] = frame(window)
            result["choiceDowns"] = choice.presses
            if let child = choice.window {
                result["childFrame"] = frame(child)
                result["childWindow"] = child.windowNumber
            }
        }
        return result
    }
}

let screen = NSScreen.screens[0].visibleFrame
let sibling = Document("sibling", x: screen.minX + 18)
let target = Document("target", x: screen.minX + (resizedImage ? 55 : 399))
let handoffTest = CommandLine.arguments.contains("--shared-editor")
let trackForeground = handoffTest || CommandLine.arguments.contains("--observe-foreground")
var sharedEditor = false, switched = false, targetWasForeground = false, samples = 0
let retainedCellTest = CommandLine.arguments.contains("--retained-cell")
var closedRetainedDocument = false
var cellInputs = ["target": [String](), "sibling": [String]()]
if retainedCellTest {
    _ = NSEvent.addLocalMonitorForEvents(matching: [.leftMouseDown, .keyDown]) { event in
        if let doc = [target, sibling].first(where: { event.window === $0.window }) {
            if event.type == .keyDown { cellInputs[doc.name, default: []].append("key") }
            else {
                for (name, field) in [("A1", doc.a1), ("B2", doc.b2)] {
                    if field.bounds.contains(field.convert(event.locationInWindow, from: nil)) {
                        cellInputs[doc.name, default: []].append(name)
                    }
                }
            }
        }
        return event
    }
}
if handoffTest { target.b2.stringValue = "keep B2" }
let deadline = ProcessInfo.processInfo.systemUptime + 150
Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { _ in
    if retainedCellTest {
        if FileManager.default.fileExists(atPath: directory.appendingPathComponent("match-titles").path) {
            target.window.title = prefix
            sibling.window.title = prefix
        }
        if !closedRetainedDocument && FileManager.default.fileExists(atPath: directory.appendingPathComponent("remove-original").path) {
            target.window.close()
            closedRetainedDocument = true
        }
    }
    var state: [String: Any] = ["sibling": sibling.record, "target": target.record]
    if retainedCellTest {
        state["sameTitles"] = target.window.title == sibling.window.title
        state["originalClosed"] = closedRetainedDocument
        state["cellInputs"] = cellInputs
        state["siblingB2IsResponder"] = sibling.window.firstResponder === sibling.b2
            || sibling.b2.currentEditor().map { sibling.window.firstResponder === $0 } == true
    }
    if trackForeground {
        samples += 1
        targetWasForeground = targetWasForeground || NSWorkspace.shared.frontmostApplication?.processIdentifier == getpid()
        state["foregroundSeen"] = targetWasForeground
        state["samples"] = samples
        state["fixturePID"] = Int(getpid())
        state["documentWindowNumbers"] = ["target": target.window.windowNumber, "sibling": sibling.window.windowNumber]
        state["targetB2IsResponder"] = target.window.firstResponder === target.b2
            || target.b2.currentEditor().map { target.window.firstResponder === $0 } == true
    }
    if handoffTest {
        let request = directory.appendingPathComponent("handoff-to-b2")
        if !switched, FileManager.default.fileExists(atPath: request.path) {
            let previous = target.a1.currentEditor()
            let accepted = target.window.makeFirstResponder(target.b2)
            switched = true
            sharedEditor = accepted && previous != nil && previous === target.b2.currentEditor()
        }
        state["editor"] = ["A1": target.a1.currentEditor() != nil, "B2": target.b2.currentEditor() != nil,
                           "switched": switched, "sameObject": sharedEditor, "foregroundSeen": targetWasForeground]
    }
    let data = try! JSONSerialization.data(withJSONObject: state)
    try! data.write(to: directory.appendingPathComponent("state.json"), options: .atomic)
    if FileManager.default.fileExists(atPath: directory.appendingPathComponent("stop").path)
        || ProcessInfo.processInfo.systemUptime > deadline { exit(0) }
}
app.run()
