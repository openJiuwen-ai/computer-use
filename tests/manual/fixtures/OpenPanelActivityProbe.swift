// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

func selection(_ field: AXUIElement) -> [Int]? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(field, kAXSelectedTextRangeAttribute as CFString, &value) == .success,
          let value, CFGetTypeID(value) == AXValueGetTypeID() else { return nil }
    var range = CFRange()
    guard AXValueGetValue(unsafeDowncast(value, to: AXValue.self), .cfRange, &range) else { return nil }
    return [range.location, range.length]
}

// Read the disposable host's sheet, search field and requested button. Skip file rows.
func fieldFacts(_ pid: pid_t, marker: String, onSearchField: (AXUIElement) -> Void = { _ in }) throws -> [[String: Any]] {
    let bundle = Bundle.main.bundleURL.resolvingSymlinksInPath()
    guard NSRunningApplication(processIdentifier: pid)?.bundleURL?.resolvingSymlinksInPath() == bundle
    else { throw CocoaError(.validationMissingMandatoryProperty) }
    func value(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
        var result: CFTypeRef?
        return AXUIElementCopyAttributeValue(element, name as CFString, &result) == .success ? result : nil
    }
    func rect(_ element: AXUIElement) -> [CGFloat]? {
        guard let position = value(element, kAXPositionAttribute), let size = value(element, kAXSizeAttribute),
              CFGetTypeID(position) == AXValueGetTypeID(), CFGetTypeID(size) == AXValueGetTypeID() else { return nil }
        var p = CGPoint.zero, s = CGSize.zero
        guard AXValueGetValue(unsafeDowncast(position, to: AXValue.self), .cgPoint, &p),
              AXValueGetValue(unsafeDowncast(size, to: AXValue.self), .cgSize, &s) else { return nil }
        return [p.x, p.y, s.width, s.height]
    }
    let root = AXUIElementCreateApplication(pid)
    typealias ReadPID = @convention(c) (AXUIElement, UnsafeMutablePointer<pid_t>) -> Int32
    typealias ReadWindow = @convention(c) (AXUIElement, UnsafeMutablePointer<CGWindowID>) -> Int32
    let actualPID = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "_AXUIElementGetActualPid")
        .map { unsafeBitCast($0, to: ReadPID.self) }
    let actualWindow = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "_AXUIElementGetWindow")
        .map { unsafeBitCast($0, to: ReadWindow.self) }
    let focused = value(root, kAXFocusedUIElementAttribute)
    var pending = value(root, kAXWindowsAttribute) as? [AXUIElement] ?? []
    var visited = Set<AXUIElement>(), output = [[String: Any]]()
    let skipped = [kAXTableRole, kAXOutlineRole, kAXListRole, kAXRowRole, kAXCellRole, kAXColumnRole]
    while let element = pending.popLast(), visited.count < 600 {
        guard visited.insert(element).inserted else { continue }
        let role = value(element, kAXRoleAttribute) as? String ?? ""
        let search = value(element, kAXSubroleAttribute) as? String == kAXSearchFieldSubrole
        let button = role == kAXButtonRole && value(element, kAXTitleAttribute) as? String == marker
        if search || role == kAXSheetRole || button, let bounds = rect(element) {
            var row: [String: Any] = ["kind": button ? "button" : search ? "field" : "sheet", "rect": bounds]
            if button { row["enabled"] = value(element, kAXEnabledAttribute) as? Bool }
            var wid: CGWindowID = 0, owner: pid_t = 0
            if actualWindow?(element, &wid) == 0, wid != 0 { row["observedWindowID"] = wid }
            if search {
                onSearchField(element)
                row["focused"] = value(element, kAXFocusedAttribute) as? Bool
                row["appFocusMatch"] = focused.map { CFEqual($0, element) }
                row["hostLocallyActive"] = value(root, kAXFrontmostAttribute) as? Bool
                if actualPID?(element, &owner) == 0, owner > 0 {
                    row["providerPID"] = owner
                    row["providerLocallyActive"] = value(AXUIElementCreateApplication(owner), kAXFrontmostAttribute) as? Bool
                }
                row["selection"] = selection(element)
                let match = (value(element, kAXValueAttribute) as? String).map { $0 == marker }
                row["hasTestText"] = match as Any? ?? NSNull()
            }
            output.append(row)
        }
        if !skipped.contains(role) { pending += value(element, kAXChildrenAttribute) as? [AXUIElement] ?? [] }
    }
    return output
}

if CommandLine.arguments.count == 4, CommandLine.arguments[1] == "--facts",
   let pid = pid_t(CommandLine.arguments[2]) {
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: fieldFacts(pid, marker: CommandLine.arguments[3])))
    exit(0)
}

// Establish the visible-file initial condition in the disposable panel's column view.
// Scroll only its horizontal browser scrollbar. Other user and fixture windows are outside this walk.
if CommandLine.arguments.count == 3, CommandLine.arguments[1] == "--reveal-file-column",
   let pid = pid_t(CommandLine.arguments[2]) {
    guard NSRunningApplication(processIdentifier: pid)?.bundleURL?.resolvingSymlinksInPath() ==
        Bundle.main.bundleURL.resolvingSymlinksInPath() else { exit(1) }
    func read(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
        var value: CFTypeRef?
        return AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success ? value : nil
    }
    let application = AXUIElementCreateApplication(pid)
    let windows = read(application, kAXWindowsAttribute) as? [AXUIElement] ?? []
    var pending = windows.map { ($0, false) }, seen = Set<AXUIElement>(), bars = Set<AXUIElement>()
    while let (node, inBrowser) = pending.popLast(), seen.count < 150 {
        guard seen.insert(node).inserted else { continue }
        let role = read(node, kAXRoleAttribute) as? String
        if inBrowser, role == kAXScrollBarRole, read(node, kAXOrientationAttribute) as? String == kAXHorizontalOrientationValue {
            bars.insert(node)
        }
        if [kAXWindowRole, kAXSheetRole, kAXGroupRole, kAXSplitGroupRole, kAXBrowserRole, kAXScrollAreaRole].contains(role) {
            let children = read(node, kAXChildrenAttribute) as? [AXUIElement] ?? []
            pending += children.map { ($0, inBrowser || role == kAXBrowserRole) }
        }
    }
    guard bars.count <= 1 else { exit(1) }
    if let bar = bars.first, read(bar, kAXEnabledAttribute) as? Bool == true {
        guard AXUIElementSetAttributeValue(bar, kAXValueAttribute as CFString, NSNumber(value: 1.0)) == .success else { exit(1) }
    }
    exit(0)
}

// Sample the same retained, independently located field through SDK dispatch and foreground return.
if CommandLine.arguments.count == 5, CommandLine.arguments[1] == "--watch-selection",
   let pid = pid_t(CommandLine.arguments[2]) {
    var fields = [AXUIElement]()
    let facts = try fieldFacts(pid, marker: CommandLine.arguments[3]) { fields.append($0) }
    guard fields.count == 1, facts.contains(where: { $0["kind"] as? String == "field" &&
        $0["hasTestText"] as? Bool == true && $0["appFocusMatch"] as? Bool == true })
    else { exit(1) }
    let until = ProcessInfo.processInfo.systemUptime + 25
    let stop = CommandLine.arguments[4]
    repeat {
        let start = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)
        let range = selection(fields[0])
        let sample: [String: Any] = ["startNs": start, "endNs": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW),
                                     "selection": range as Any? ?? NSNull()]
        var line = try JSONSerialization.data(withJSONObject: sample)
        line.append(10)
        FileHandle.standardOutput.write(line)
        Thread.sleep(forTimeInterval: 0.01)
    } while ProcessInfo.processInfo.systemUptime < until && !FileManager.default.fileExists(atPath: stop)
    exit(0)
}

final class Document: NSObject {
    let window: NSWindow
    var clicks = 0
    init(title: String, rect: CGRect) {
        window = NSWindow(contentRect: rect, styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false)
        super.init()
        window.title = title
        let button = NSButton(title: "Document button", target: self, action: #selector(countClick))
        button.frame = .init(x: 25, y: 24, width: 160, height: 28)
        window.contentView?.addSubview(button)
        window.orderBack(nil)
    }
    @objc func countClick() { clicks += 1 }
}

let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let app = NSApplication.shared
app.setActivationPolicy(.regular)
let testCommands = CommandLine.arguments.contains("--test-commands")
let editMenu = NSMenu(title: "Edit")
var menuSentAt = [UInt64]()
var hostCommandDowns = [[String: Any]]()
var menuControl: [String: Any]?
if testCommands {
    let main = NSMenu()
    let appItem = main.addItem(withTitle: "Application", action: nil, keyEquivalent: "")
    appItem.submenu = NSMenu(title: "Application")
    let edit = main.addItem(withTitle: "Edit", action: nil, keyEquivalent: "")
    edit.submenu = editMenu
    editMenu.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
    app.mainMenu = main
    _ = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
        if event.modifierFlags.contains(.command), event.charactersIgnoringModifiers?.lowercased() == "a" {
            hostCommandDowns.append(["timeNs": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW),
                                     "window": event.windowNumber, "keyWindow": app.keyWindow?.windowNumber as Any? ?? NSNull()])
        }
        return event
    }
    _ = NotificationCenter.default.addObserver(forName: NSMenu.didSendActionNotification, object: editMenu,
                                                queue: nil) { _ in
        menuSentAt.append(clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW))
    }
}
let other = Document(title: "CUA sibling document", rect: .init(x: 30, y: 70, width: 220, height: 130))
let target = Document(title: "CUA sheet document", rect: .init(x: 170, y: 140, width: 720, height: 360))
final class FileSelection: NSObject, NSOpenSavePanelDelegate {
    var events = [[String: Any]]()
    func panelSelectionDidChange(_ sender: Any?) {
        guard let open = sender as? NSOpenPanel else { return }
        let names = open.urls.map { ["Amber", "Cobalt"].contains($0.lastPathComponent) ? $0.lastPathComponent : "other" }
        events.append(["files": names, "at": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)])
    }
}
let fileSelection = FileSelection()
var panel: NSOpenPanel?
var generation = 0
var replacementRequested = false
var closedPanel: [String: Any]?
var dismissals: [[String: Any]] = []
func presentPanel() {
    let open = NSOpenPanel()
    generation += 1
    panel = open
    open.directoryURL = directory.appendingPathComponent("empty", isDirectory: true)
    let chooseFolder = CommandLine.arguments.contains("--choose-folder")
    let chooseFile = CommandLine.arguments.contains("--choose-file")
    open.canChooseDirectories = chooseFolder
    open.canChooseFiles = !chooseFolder
    if chooseFolder { open.prompt = "Use Folder" }
    if chooseFile {
        open.prompt = "Use File"
        if !CommandLine.arguments.contains("--without-selection-delegate") { open.delegate = fileSelection }
    }
    let presentedGeneration = generation
    open.beginSheetModal(for: target.window) { response in
        var result: [String: Any] = ["generation": presentedGeneration, "cancelled": response == .cancel,
                                     "timeNs": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)]
        if chooseFolder {
            let expected = directory.appendingPathComponent("empty").resolvingSymlinksInPath().standardizedFileURL
            result["choseFixtureFolder"] = response == .OK
                && open.urls.map { $0.resolvingSymlinksInPath().standardizedFileURL.path } == [expected.path]
        }
        if chooseFile {
            let expected = directory.appendingPathComponent("empty/Cobalt").resolvingSymlinksInPath().standardizedFileURL
            result["choseFixtureFile"] = response == .OK
                && open.urls.map { $0.resolvingSymlinksInPath().standardizedFileURL.path } == [expected.path]
        }
        dismissals.append(result)
        guard replacementRequested, generation == 1,
              !FileManager.default.fileExists(atPath: directory.appendingPathComponent("stop").path) else { return }
        let status: [String: Any] = ["callbackNs": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW),
            "appKitVisible": open.isVisible, "attachedToDocument": target.window.attachedSheet === open,
            "windowNumber": open.windowNumber]
        closedPanel = status
        try? JSONSerialization.data(withJSONObject: status).write(to: directory.appendingPathComponent("closed.json"), options: .atomic)
        DispatchQueue.main.async { presentPanel() }
    }
}
var firstForeground: UInt64?
var lastElsewhere: UInt64?
// Match the owned document in the same CG namespace used by the independent order observer.
func documentCGWindowID() -> Int? {
    guard let top = NSScreen.screens.first?.frame.maxY,
          let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], 0) as? [[String: Any]]
    else { return nil }
    let frame = target.window.frame
    let expected = CGRect(x: frame.minX, y: top - frame.maxY, width: frame.width, height: frame.height)
    let matches = list.filter { row in
        guard row[kCGWindowOwnerPID as String] as? pid_t == getpid(),
              let bounds = row[kCGWindowBounds as String] as? [String: Any],
              let rect = CGRect(dictionaryRepresentation: bounds as CFDictionary),
              rect.equalTo(expected) else { return false }
        return (row[kCGWindowName as String] as? String).map { $0.isEmpty || $0 == target.window.title } ?? true
    }
    return matches.count == 1 ? matches[0][kCGWindowNumber as String] as? Int : nil
}
var documentID: Int?
var selectionBeforeConfirm: [String: Any]?
let deadline = ProcessInfo.processInfo.systemUptime + 120
let timer = Timer(timeInterval: 0.025, repeats: true) { _ in
    if documentID == nil { documentID = documentCGWindowID() }
    if firstForeground == nil, let front = NSWorkspace.shared.frontmostApplication?.processIdentifier, front > 0 {
        let observed = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)
        if front == getpid() { firstForeground = observed } else { lastElsewhere = observed }
    }
    if FileManager.default.fileExists(atPath: directory.appendingPathComponent("stop").path)
        || ProcessInfo.processInfo.systemUptime > deadline {
        panel?.cancel(nil)
        app.terminate(nil)
        return
    }
    if panel == nil, FileManager.default.fileExists(atPath: directory.appendingPathComponent("present").path) {
        presentPanel()
    }
    if generation == 1, !replacementRequested, FileManager.default.fileExists(atPath: directory.appendingPathComponent("replace").path) {
        replacementRequested = true
        panel?.cancel(nil)
    }
    if testCommands, menuControl == nil, FileManager.default.fileExists(atPath: directory.appendingPathComponent("menu-control").path),
       let panel, target.window.attachedSheet === panel {
        // Exercise only our own AppKit menu and its ordinary nil-target responder chain.
        // The event is passed to this menu directly; it is never posted to the desktop or another process.
        let event = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [.command],
                                     timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: panel.windowNumber,
                                     context: nil, characters: "a", charactersIgnoringModifiers: "a",
                                     isARepeat: false, keyCode: 0)!
        let start = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)
        let handled = app.mainMenu?.performKeyEquivalent(with: event) == true
        menuControl = ["startNs": start, "endNs": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW), "handled": handled]
    }
    var state: [String: Any] = ["pid": getpid(), "firstForegroundNs": firstForeground as Any? ?? NSNull(),
        "lastElsewhereNs": lastElsewhere as Any? ?? NSNull(), "documentCGWindowID": documentID as Any? ?? NSNull(),
        "hasSheet": target.window.attachedSheet != nil, "parentClicks": target.clicks, "siblingClicks": other.clicks,
        "generation": generation, "dismissals": dismissals, "originalClose": closedPanel as Any? ?? NSNull()]
    if CommandLine.arguments.contains("--choose-file") {
        state["fileSelections"] = fileSelection.events
        if selectionBeforeConfirm == nil, let panel, target.window.attachedSheet === panel,
           FileManager.default.fileExists(atPath: directory.appendingPathComponent("inspect-selection").path) {
            let expected = directory.appendingPathComponent("empty/Cobalt").resolvingSymlinksInPath().standardizedFileURL
            let files = panel.urls.map { $0.resolvingSymlinksInPath().standardizedFileURL.path }
            selectionBeforeConfirm = ["generation": generation, "onlyCobalt": files == [expected.path],
                                      "timeNs": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)]
        }
        state["selectionBeforeConfirm"] = selectionBeforeConfirm
    }
    if testCommands {
        state["menuSentAtNs"] = menuSentAt
        state["hostCommandDowns"] = hostCommandDowns
        state["menuControl"] = menuControl
    }
    if let data = try? JSONSerialization.data(withJSONObject: state) {
        try? data.write(to: directory.appendingPathComponent("state.json"), options: .atomic)
    }
}
RunLoop.main.add(timer, forMode: .common)
app.run()
