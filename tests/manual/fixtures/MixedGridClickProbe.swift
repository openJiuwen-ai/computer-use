// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Darwin

let arguments = CommandLine.arguments
let directory = URL(fileURLWithPath: arguments[1])
guard dlopen(arguments[3], RTLD_LAZY | RTLD_LOCAL) != nil else {
    if let error = dlerror() { fputs(error, stderr) }
    exit(2)
}

final class Table: NSView {
    let field = NSTextField(frame: NSRect(x: 80, y: 50, width: 180, height: 38))
    let row = NSAccessibilityElement()
    var directCell: NSAccessibilityElement?

    override init(frame: NSRect) {
        super.init(frame: frame)
        setAccessibilityElement(true)
        setAccessibilityRole(.table)
        field.stringValue = "Original native editor"
        addSubview(field)
        field.setAccessibilityParent(self)
        row.setAccessibilityRole(.row)
        row.setAccessibilityParent(self)
        row.setAccessibilityChildren([field])
        setAccessibilityChildren([row])
    }
    required init?(coder: NSCoder) { fatalError() }
    override func accessibilityHitTest(_ point: NSPoint) -> Any? {
        guard let window else { return nil }
        let local = convert(window.convertPoint(fromScreen: point), from: nil)
        if field.frame.contains(local) { return directCell ?? (field as AnyObject) }
        return super.accessibilityHitTest(point)
    }
    override func accessibilityChildren() -> [Any]? {
        if let directCell { return [directCell] }
        return super.accessibilityChildren()
    }
}
final class ProbeWindow: NSWindow {
    var events = [String]()
    var selections = 0
    override func setAccessibilityMain(_ flag: Bool) {
        super.setAccessibilityMain(flag)
        if flag { selections += 1 }
    }
    override func accessibilityHitTest(_ point: NSPoint) -> Any? {
        if let table = contentView as? Table, let cell = table.directCell, cell.accessibilityFrame().contains(point) {
            return cell
        }
        return super.accessibilityHitTest(point)
    }
    override func sendEvent(_ event: NSEvent) {
        if [.leftMouseDown, .leftMouseUp].contains(event.type), let table = contentView as? Table {
            let receiver = table.hitTest(table.convert(event.locationInWindow, from: nil))
            let original = receiver === table.field || receiver?.isDescendant(of: table.field) == true
            events.append(original ? event.type == .leftMouseDown ? "down" : "up" : "wrong")
            // Keep the field editor's private tracking loop from consuming mouseUp.
            return
        }
        super.sendEvent(event)
    }
}
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let window = ProbeWindow(contentRect: NSRect(x: 0, y: 0, width: 340, height: 152),
                         styleMask: [.titled, .closable], backing: .buffered, defer: false)
let table = Table(frame: NSRect(x: 0, y: 0, width: 340, height: 152))
window.title = arguments[2]
window.contentView = table
let screen = NSScreen.main!.visibleFrame
window.setFrameOrigin(NSPoint(x: NSEvent.mouseLocation.x < screen.midX ? screen.maxX - 380 : screen.minX + 25,
                              y: screen.minY + 55))
window.orderBack(nil)
let cover = ProbeWindow(contentRect: table.bounds, styleMask: [.titled], backing: .buffered, defer: true)
cover.title = arguments[2] + " grid"
let grid = Table(frame: table.bounds)
grid.setAccessibilityRows([])
grid.setAccessibilityVisibleRows([])
cover.contentView = grid
cover.setFrame(window.frame, display: false)
let cell = NSAccessibilityElement()
cell.setAccessibilityRole(.textField)
cell.setAccessibilityLabel("Grid cell")
cell.setAccessibilityParent(grid)
cell.setAccessibilityFrame(cover.convertToScreen(grid.convert(grid.field.frame, to: nil)))
grid.directCell = cell
var previousMode = ""
let timer = Timer.scheduledTimer(withTimeInterval: 0.03, repeats: true) { _ in
    let mode = (try? String(contentsOf: directory.appendingPathComponent("mode"), encoding: .utf8)) ?? "published"
    if mode == "stop" { app.terminate(nil) }
    if mode != previousMode {
        if mode == "covered" { cover.order(.above, relativeTo: window.windowNumber) }
        if mode == "editor-over-grid" { window.order(.above, relativeTo: cover.windowNumber) }
        previousMode = mode
    }
    let rows = mode == "empty" ? [] : [table.row]
    table.setAccessibilityRows(rows)
    table.setAccessibilityVisibleRows(rows)
    let frame = window.convertToScreen(table.convert(table.field.frame, to: nil))
    let values: [String: Any] = [
        "pid": getpid(), "front": NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1,
        "mode": mode, "events": window.events, "coverEvents": cover.events,
        "editorSelections": window.selections, "gridSelections": cover.selections,
        "cursorOutside": !frame.contains(NSEvent.mouseLocation),
        "x": (frame.midX - window.frame.minX) / window.frame.width, "y": (window.frame.maxY - frame.midY) / window.frame.height
    ]
    try? JSONSerialization.data(withJSONObject: values).write(to: directory.appendingPathComponent("state.json"), options: .atomic)
}
app.run()
