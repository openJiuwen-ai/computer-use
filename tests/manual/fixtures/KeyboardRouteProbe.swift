// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Darwin

// The two processes see only their own events. The operator supplies the three digits.
let root = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let role = CommandLine.arguments[2]
precondition(["original", "target", "typing", "check-editor"].contains(role))
let app = NSApplication.shared
let workspace = NSWorkspace.shared
let markers = ["1": "before", "5": "during", "9": "after"]
var phase = "waiting"

func now() -> UInt64 { clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW) }

func marker(_ event: NSEvent) -> String? {
    guard event.type == .keyDown,
          event.modifierFlags.intersection([.command, .control, .option, .shift]).isEmpty,
          let key = event.characters else { return nil }
    return markers[key]
}

final class Editor: NSTextView {
    private var pending: (phase: String, downNs: UInt64)?
    private(set) var matches = [[String: Any]]()

    override func keyDown(with event: NSEvent) {
        guard let name = marker(event), name == phase else { return }
        pending = (name, now())
        defer { pending = nil }
        super.keyDown(with: event)
    }

    override func didChangeText() {
        super.didChangeText()
        if let pending, markers[string] == pending.phase {
            matches.append(["phase": pending.phase, "downNs": pending.downNs, "editNs": now(),
                            "front": workspace.frontmostApplication?.processIdentifier == getpid(),
                            "key": window?.isKeyWindow == true, "responder": window?.firstResponder === self])
        }
        // No input contents in the state file, undo manager, or persistent editor.
        string = ""
    }
}

final class Rows: NSObject, NSTableViewDataSource, NSTableViewDelegate {
    var selections = [Int]()
    func numberOfRows(in tableView: NSTableView) -> Int { 2 }
    func tableView(_ tableView: NSTableView, viewFor column: NSTableColumn?, row: Int) -> NSView? {
        NSTextField(labelWithString: "Route row \(row)")
    }
    func tableViewSelectionDidChange(_ notification: Notification) {
        guard let table = notification.object as? NSTableView, table.selectedRow >= 0 else { return }
        selections.append(table.selectedRow)
    }
}

final class Table: NSTableView {
    var downs = [Int]()
    override func mouseDown(with event: NSEvent) {
        downs.append(row(at: convert(event.locationInWindow, from: nil)))
        super.mouseDown(with: event)
    }
}

let check = role == "check-editor"
let foreground = role == "original" || check
app.setActivationPolicy(check ? .prohibited : foreground ? .regular : .accessory)
let window = NSWindow(contentRect: NSRect(x: 120, y: 240, width: 470, height: 125),
                      styleMask: [.titled, .closable], backing: .buffered, defer: false)
let editor = Editor(frame: NSRect(x: 12, y: 12, width: 445, height: 50))
let prompt = NSTextField(labelWithString: "")
let table = Table(frame: NSRect(x: 12, y: 12, width: 440, height: 100))
let rows = Rows()
let typing = NSTextView(frame: NSRect(x: 12, y: 12, width: 445, height: 90))
var received = [String]()
var sdkKeyDowns = 0
var foregroundLost = false
let monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
    if let name = marker(event) { received.append(name) }
    if event.characters == "z" { sdkKeyDowns += 1 }
    return check ? nil : event
}
if foreground {
    window.title = "CUA Keyboard Route — Original Editor"
    editor.isRichText = false
    editor.allowsUndo = false
    prompt.frame = NSRect(x: 12, y: 72, width: 445, height: 35)
    window.contentView?.addSubview(prompt)
    window.contentView?.addSubview(editor)
    window.initialFirstResponder = editor
    window.makeFirstResponder(editor)
} else if role == "typing" {
    window.title = "CUA Keyboard Route — Background Editor"
    typing.isRichText = false
    typing.isAutomaticTextReplacementEnabled = false
    typing.setAccessibilityLabel("Background typing field")
    window.contentView?.addSubview(typing)
    window.initialFirstResponder = typing
    window.makeFirstResponder(typing)
} else {
    window.title = "CUA Keyboard Route — Background Table"
    let column = NSTableColumn(identifier: NSUserInterfaceItemIdentifier("row"))
    column.width = 430
    table.addTableColumn(column)
    table.headerView = nil
    table.rowHeight = 37
    table.dataSource = rows
    table.delegate = rows
    table.reloadData()
    window.contentView?.addSubview(table)
}

if check {
    // Windowless local control: exercise AppKit's text system without routing a system event.
    phase = "during"
    for character in ["q", "5"] {
        let event = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [], timestamp: 0,
                                     windowNumber: 0, context: nil, characters: character,
                                     charactersIgnoringModifiers: character, isARepeat: false, keyCode: 23)!
        editor.keyDown(with: event)
        app.sendEvent(event)
    }
    editor.insertText("5", replacementRange: NSRange(location: NSNotFound, length: 0))
    precondition(editor.matches.count == 1 && editor.matches.first?["phase"] as? String == "during")
    precondition(editor.string.isEmpty && received == ["during"] && !window.isVisible)
    let result: [String: Any] = ["windowShown": window.isVisible, "editedMarkers": editor.matches.count,
                                 "recipientMatches": received.count, "localEventsOnly": true]
    FileHandle.standardOutput.write(try! JSONSerialization.data(withJSONObject: result))
    exit(0)
}

window.orderBack(nil)
let messages = ["before": "请按一次 1，然后等提示变化。",
                "during": "后台操作已开始。请按一次 5，留在这个窗口。",
                "after": "后台操作已结束。请按一次 9，即可完成。",
                "waiting": "正在准备后台测试窗口…"]
let expiry = ProcessInfo.processInfo.systemUptime + 180
let timer = Timer(timeInterval: 0.025, repeats: true) { _ in
    if foreground {
        let previous = phase
        phase = (try? String(contentsOf: root.appendingPathComponent("phase"), encoding: .utf8)) ?? "waiting"
        if phase == "before", previous != phase {
            app.activate(ignoringOtherApps: true)
            window.makeKeyAndOrderFront(nil)
            window.makeFirstResponder(editor)
        }
        if prompt.stringValue != messages[phase] { prompt.stringValue = messages[phase] ?? "" }
    }
    let front = workspace.frontmostApplication?.processIdentifier == getpid()
    if foreground && !editor.matches.isEmpty && !front { foregroundLost = true }
    let state: [String: Any] = ["pid": getpid(), "sampleNs": now(), "phase": phase, "received": received,
                                "edits": editor.matches, "front": front, "foregroundLost": foregroundLost,
                                "downs": table.downs, "selections": rows.selections, "sdkKeyDowns": sdkKeyDowns,
                                "typedCount": typing.string.count, "onlySdkText": typing.string.allSatisfy { $0 == "z" }]
    let data = try! JSONSerialization.data(withJSONObject: state)
    try! data.write(to: root.appendingPathComponent("state.json"), options: .atomic)
    if FileManager.default.fileExists(atPath: root.appendingPathComponent("stop").path)
        || ProcessInfo.processInfo.systemUptime > expiry { app.terminate(nil) }
}
RunLoop.main.add(timer, forMode: .common)
app.run()
