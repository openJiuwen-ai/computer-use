// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

let directory = URL(fileURLWithPath: CommandLine.arguments[1])
let app = NSApplication.shared
let titleCommand = CommandLine.arguments.contains("--title-command")
let testPanel = CommandLine.arguments.contains("--aux-panel")
var panel: NSPanel?
var panelDefaultHides: Bool?
var panelOnScreenSamples = 0, panelOffScreenSamples = 0, panelMissingSamples = 0, panelUnknownSamples = 0
app.setActivationPolicy(titleCommand ? .accessory : .regular)
let nonKeyWindow = CommandLine.arguments.contains("--non-key")
let endEditingAction = CommandLine.arguments.contains("--end-editing-action")
let replaceSelection = CommandLine.arguments.contains("--replace-selection")
let resignActivity = CommandLine.arguments.contains("--resign-activity")
let activityButton = CommandLine.arguments.contains("--activity-button")
final class ActivityWindow: NSWindow {
    var commandTitle: NSButton?
    var presses = [[String: Any]]()
    override func accessibilityTitleUIElement() -> Any? { commandTitle ?? super.accessibilityTitleUIElement() }
    override func sendEvent(_ event: NSEvent) {
        if (titleCommand || activityButton || nonKeyWindow) && event.type == .leftMouseDown {
            presses.append(["point": [event.locationInWindow.x, event.locationInWindow.y],
                            "active": NSApp.isActive, "key": isKeyWindow])
        }
        super.sendEvent(event)
    }
    override var canBecomeKey: Bool { nonKeyWindow ? false : super.canBecomeKey }
    override func isAccessibilityModal() -> Bool {
        let request = directory.appendingPathComponent("delay-modal-read")
        if FileManager.default.fileExists(atPath: request.path) {
            try? FileManager.default.removeItem(at: request)
            try? Data().write(to: directory.appendingPathComponent("modal-read-started"))
            Thread.sleep(forTimeInterval: 1.2)
            try? Data().write(to: directory.appendingPathComponent("modal-read-finished"))
        }
        return super.isAccessibilityModal()
    }
}
let window = ActivityWindow(contentRect: .init(x: 360, y: 320, width: 420, height: 210),
                      styleMask: [.titled, .closable], backing: .buffered, defer: false)
let countActions = CommandLine.arguments.contains("--count-actions")
window.title = countActions ? directory.lastPathComponent : "Application activity fixture"
let completed = NSTextField(labelWithString: "Completed 0 runs")
if countActions {
    completed.frame = .init(x: 175, y: 18, width: 225, height: 25)
    window.contentView?.addSubview(completed)
}
var downs = [Int](), businessSelections = 0, activations = 0, deactivations = 0, frontmostSeen = false
var lastPress: CGPoint?

final class Table: NSTableView {
    override func mouseDown(with event: NSEvent) {
        if replaceSelection { lastPress = event.locationInWindow }
        downs.append(row(at: convert(event.locationInWindow, from: nil)))
        super.mouseDown(with: event)
    }
}
final class Rows: NSObject, NSTableViewDataSource, NSTableViewDelegate {
    func numberOfRows(in tableView: NSTableView) -> Int { 2 }
    func tableView(_ tableView: NSTableView, viewFor column: NSTableColumn?, row: Int) -> NSView? {
        NSTextField(labelWithString: row == 0 ? "Protected row" : "Select this test row")
    }
    func tableViewSelectionDidChange(_ notification: Notification) {
        if let table = notification.object as? NSTableView, table.selectedRow >= 0 { businessSelections += 1 }
    }
}
let rows = Rows()
func makeTable() -> Table {
    let table = Table(frame: .init(x: 20, y: 61, width: 380, height: 117))
    let column = NSTableColumn(identifier: .init("Name"))
    column.width = 354
    table.addTableColumn(column)
    table.headerView = nil
    table.rowHeight = 46
    table.allowsEmptySelection = true
    table.dataSource = rows
    table.delegate = rows
    table.reloadData()
    return table
}
var table = makeTable(), tableReplaced = false
window.contentView?.addSubview(table)
let editor = NSTextField(frame: .init(x: 20, y: 18, width: 165, height: 25))
let otherField = NSTextField(frame: .init(x: 204, y: 18, width: 165, height: 25))
final class Actions: NSObject {
    var events = [String]()
    var buttonActivity = [Bool]()
    @objc func commit(_ sender: NSTextField) { events.append(sender === editor ? "commit draft" : "commit neighbor") }
    @objc func performButton(_ sender: NSButton) {
        buttonActivity.append(NSApp.isActive)
        events.append("button")
        if countActions {
            completed.stringValue = buttonActivity.count == 1 ? "Completed 1 run." : "Completed \(buttonActivity.count) runs"
        }
    }
}
let actions = Actions()
let menuButton = NSPopUpButton(frame: .init(x: 204, y: 16, width: 145, height: 28), pullsDown: false)
var menuOpens = 0, menuCloses = 0
let center = NotificationCenter.default
if CommandLine.arguments.contains("--editor") || endEditingAction {
    editor.setAccessibilityLabel("Pending edit")
    window.contentView?.addSubview(editor)
}
if endEditingAction {
    otherField.setAccessibilityLabel("Protected edit")
    otherField.stringValue = "keep neighbor"
    window.contentView?.addSubview(otherField)
    for field in [editor, otherField] {
        field.cell?.sendsActionOnEndEditing = true
        field.target = actions
        field.action = #selector(Actions.commit(_:))
    }
    window.initialFirstResponder = table
    window.autorecalculatesKeyViewLoop = false
    editor.nextKeyView = otherField
}
var becameKey = 0
if titleCommand {
    window.level = NSWindow.Level(rawValue: NSWindow.Level.normal.rawValue - 1)
    let controller = NSTitlebarAccessoryViewController()
    let button = NSButton(title: "Document command", target: actions, action: #selector(Actions.performButton(_:)))
    button.sizeToFit()
    controller.view = button
    controller.layoutAttribute = .right
    window.addTitlebarAccessoryViewController(controller)
    window.commandTitle = button
}
var activityButtonPoint: [CGFloat] = []
if nonKeyWindow || activityButton {
    let button = NSButton(title: "Run once", target: actions, action: #selector(Actions.performButton(_:)))
    button.frame = .init(x: 20, y: 18, width: 140, height: 25)
    window.contentView?.addSubview(button)
    let buttonCenter = button.convert(NSPoint(x: button.bounds.midX, y: button.bounds.midY), to: nil)
    activityButtonPoint = [buttonCenter.x, window.frame.height - buttonCenter.y]
    _ = center.addObserver(forName: NSWindow.didBecomeKeyNotification, object: window, queue: .main) { _ in
        becameKey += 1
    }
}
var activityNotifications = [Int]()
if activityButton {
    _ = NSEvent.addLocalMonitorForEvents(matching: .appKitDefined) { event in
        if event.subtype == .applicationActivated { activityNotifications.append(event.windowNumber) }
        return event
    }
}
if CommandLine.arguments.contains("--menu") {
    menuButton.addItems(withTitles: ["First choice", "Keep this menu open"])
    menuButton.setAccessibilityLabel("Fixture choices")
    window.contentView?.addSubview(menuButton)
    _ = center.addObserver(forName: NSMenu.didBeginTrackingNotification, object: menuButton.menu, queue: .main) { _ in
        menuOpens += 1
    }
    _ = center.addObserver(forName: NSMenu.didEndTrackingNotification, object: menuButton.menu, queue: .main) { _ in
        menuCloses += 1
    }
}
_ = center.addObserver(forName: NSApplication.didBecomeActiveNotification, object: nil, queue: .main) { _ in
    activations += 1
}
_ = center.addObserver(forName: NSApplication.didResignActiveNotification, object: nil, queue: .main) { _ in
    deactivations += 1
}
_ = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification,
                                                        object: nil, queue: .main) { note in
    let activated = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
    if activated?.processIdentifier == getpid() { frontmostSeen = true }
}
window.orderBack(nil)
let expiry = ProcessInfo.processInfo.systemUptime + 300
let sampling = Timer(timeInterval: 0.025, repeats: true) { _ in
    if resignActivity {
        let request = directory.appendingPathComponent("resign")
        if FileManager.default.fileExists(atPath: request.path) {
            try? FileManager.default.removeItem(at: request)
            // Deliver the same local notification a provider can receive between SDK calls.
            if let event = NSEvent.otherEvent(
                with: .appKitDefined, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                windowNumber: window.windowNumber, context: nil, subtype: NSEvent.EventSubtype.applicationDeactivated.rawValue,
                data1: 0, data2: 0
            ) {
                app.sendEvent(event)
            }
        }
    }
    if testPanel, panel == nil, FileManager.default.fileExists(atPath: directory.appendingPathComponent("open-panel").path) {
        let style: NSWindow.StyleMask = CommandLine.arguments.contains("--titled-panel") ? [.titled] : [.titled, .nonactivatingPanel]
        let other = NSPanel(contentRect: .init(x: 200, y: 320, width: 130, height: 80),
                            styleMask: style, backing: .buffered, defer: false)
        other.title = "Pending choices"
        panelDefaultHides = other.hidesOnDeactivate
        if !CommandLine.arguments.contains("--default-hiding-panel") { other.hidesOnDeactivate = false }
        other.level = window.level
        if CommandLine.arguments.contains("--panel-order-front-regardless") {
            other.setFrameOrigin(.init(x: window.frame.minX + 36, y: window.frame.minY + 76))
            other.orderFrontRegardless()
        } else {
            other.orderBack(nil)
        }
        panel = other
    }
    let move = directory.appendingPathComponent("move-selection")
    if replaceSelection, FileManager.default.fileExists(atPath: move.path) {
        try? FileManager.default.removeItem(at: move)
        table.frame.origin.y -= table.rect(ofRow: 1).midY - table.rect(ofRow: 0).midY
        window.makeFirstResponder(table)
        table.selectRowIndexes(IndexSet(integer: 0), byExtendingSelection: false)
    }
    let replacement = directory.appendingPathComponent("replace-table")
    if replaceSelection, FileManager.default.fileExists(atPath: replacement.path) {
        try? FileManager.default.removeItem(at: replacement)
        let next = makeTable()
        window.contentView?.replaceSubview(table, with: next)
        table = next
        window.makeFirstResponder(table)
        table.selectRowIndexes(IndexSet(integer: 1), byExtendingSelection: false)
        tableReplaced = true
    }
    let clear = directory.appendingPathComponent("clear")
    if FileManager.default.fileExists(atPath: clear.path) {
        table.deselectAll(nil)
        try? FileManager.default.removeItem(at: clear)
    }
    if NSWorkspace.shared.frontmostApplication?.processIdentifier == getpid() { frontmostSeen = true }
    var state: [String: Any] = ["selected": table.selectedRow, "selections": businessSelections, "down": downs,
        "active": app.isActive, "key": window.isKeyWindow, "activations": activations, "deactivations": deactivations,
        "frontmostSeen": frontmostSeen, "pid": getpid(),
        "editing": editor.currentEditor() != nil, "text": editor.stringValue,
        "menuOpens": menuOpens, "menuCloses": menuCloses]
    if endEditingAction || nonKeyWindow || replaceSelection || resignActivity || countActions {
        state["actions"] = actions.events
        state["uptime"] = ProcessInfo.processInfo.systemUptime
    }
    if titleCommand {
        state["windowDown"] = window.presses
        state["titleCommands"] = actions.events.filter { $0 == "button" }.count
    }
    if activityButton || nonKeyWindow {
        state["activityButtonPoint"] = activityButtonPoint
        state["windowDown"] = window.presses
        state["notifications"] = activityNotifications
        state["actions"] = actions.events
        state["buttonActivity"] = actions.buttonActivity
    }
    if testPanel {
        state["documentWindowNumber"] = window.windowNumber
        state["documentLevel"] = window.level.rawValue
        state["panelVisible"] = panel?.isVisible ?? false
        if let panel {
            state["defaultPanelHidesOnDeactivate"] = panelDefaultHides
            state["panelHidesOnDeactivate"] = panel.hidesOnDeactivate
            state["panelNonactivating"] = panel.styleMask.contains(.nonactivatingPanel)
            state["panelLevel"] = panel.level.rawValue
            state["panelHasParent"] = panel.parent != nil
            state["panelWindowNumber"] = panel.windowNumber
            if let rows = CGWindowListCopyWindowInfo(.optionAll, kCGNullWindowID) as? [[String: Any]] {
                let own = rows.filter { ($0[kCGWindowOwnerPID as String] as? Int32) == getpid() }
                let match = own.first {
                    ($0[kCGWindowNumber as String] as? Int) == panel.windowNumber
                        || ($0[kCGWindowName as String] as? String) == panel.title
                }
                state["panelCatalogued"] = match != nil
                state["panelOwnerPID"] = match?[kCGWindowOwnerPID as String]
                state["panelCGWindowID"] = match?[kCGWindowNumber as String]
                state["onScreenFixtureWindows"] = own.filter { $0[kCGWindowIsOnscreen as String] as? Bool == true }
                    .compactMap { $0[kCGWindowNumber as String] as? Int }
                let present = match?[kCGWindowIsOnscreen as String] as? Bool == true
                state["panelOnScreen"] = present
                if present {
                    panelOnScreenSamples += 1
                } else {
                    panelOffScreenSamples += 1
                    if panelOnScreenSamples > 0 { panelMissingSamples += 1 }
                }
            } else {
                panelUnknownSamples += 1
            }
            state["panelOnScreenSamples"] = panelOnScreenSamples
            state["panelOffScreenSamples"] = panelOffScreenSamples
            state["panelMissingSamples"] = panelMissingSamples
            state["panelUnknownSamples"] = panelUnknownSamples
        }
        state["uptime"] = ProcessInfo.processInfo.systemUptime
    }
    if replaceSelection, let lastPress {
        state["rowAtOriginalPoint"] = table.row(at: table.convert(lastPress, from: nil))
        state["tableReplaced"] = tableReplaced
    }
    if endEditingAction {
        state["submitsOnEnd"] = editor.cell?.sendsActionOnEndEditing
        state["neighborEditing"] = otherField.currentEditor() != nil
        state["neighborText"] = otherField.stringValue
    }
    if nonKeyWindow {
        state["canBecomeKey"] = window.canBecomeKey
        state["becameKey"] = becameKey
    }
    if let data = try? JSONSerialization.data(withJSONObject: state) {
        try? data.write(to: directory.appendingPathComponent("state.json"), options: .atomic)
    }
    if FileManager.default.fileExists(atPath: directory.appendingPathComponent("stop").path)
        || ProcessInfo.processInfo.systemUptime > expiry {
        menuButton.menu?.cancelTracking()
        app.terminate(nil)
    }
}
RunLoop.main.add(sampling, forMode: .common)
app.run()
