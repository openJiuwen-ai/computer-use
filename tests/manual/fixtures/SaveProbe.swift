// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// Disposable AppKit fixture: one editor and a Command-S menu action. No
// autosave, AX automation or custom shortcut handling. The optional A typing
// simulator sends key events directly to this application.
import AppKit
import Security

// Launch Services starts the cold-login fixture without command-line arguments.
let fixtureInfo = Bundle.main.infoDictionary ?? [:]
guard let evidencePath = CommandLine.arguments.dropFirst().first ?? fixtureInfo["SaveProbeEvidence"] as? String
else { exit(2) }
let evidence = URL(fileURLWithPath: evidencePath, isDirectory: true)
let isolatedRole = CommandLine.arguments.dropFirst(2).first ?? fixtureInfo["SaveProbeRole"] as? String
let isolatedProbe = ["--isolated-a", "--isolated-b", "--isolated-shared-editor"].contains(isolatedRole ?? "")
let simulateTyping = isolatedRole == "--isolated-a" && CommandLine.arguments.dropFirst(3).contains("--simulate-a-typing")

func mouseReceipt(_ event: NSEvent, kind: String) -> [String: Any] {
    let window = event.window
    let hitView = window?.contentView.flatMap { content in
        content.hitTest(content.convert(event.locationInWindow, from: nil))
    }
    return ["kind": kind, "down": event.type == .leftMouseDown, "active": NSApp.isActive,
            "window": event.windowNumber, "windowKey": window?.isKeyWindow ?? false,
            "keyWindow": NSApp.keyWindow?.windowNumber ?? -1, "inWindow": [event.locationInWindow.x, event.locationInWindow.y],
            "hitView": hitView.map { String(describing: type(of: $0)) } ?? "",
            "editorResponder": window?.firstResponder is ProbeEditor]
}

func record(_ event: [String: Any]) {
    var row = event
    row["uptime"] = ProcessInfo.processInfo.systemUptime
    let data = try! JSONSerialization.data(withJSONObject: row, options: [.sortedKeys])
    let log = evidence.appendingPathComponent("events.jsonl")
    if !FileManager.default.fileExists(atPath: log.path) {
        FileManager.default.createFile(atPath: log.path, contents: nil)
    }
    let handle = try! FileHandle(forWritingTo: log)
    try! handle.seekToEnd()
    try! handle.write(contentsOf: data + Data([10]))
    try! handle.close()
}

class ProbeApplication: NSApplication {
    private var localTypingEvent: NSEvent?

    func typeOne(in window: NSWindow, editor: NSTextView) {
        guard isActive, keyWindow === window, window.firstResponder === editor else { return }
        for type: NSEvent.EventType in [.keyDown, .keyUp] {
            guard let event = NSEvent.keyEvent(with: type, location: .zero, modifierFlags: [],
                timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber, context: nil,
                characters: "1", charactersIgnoringModifiers: "1", isARepeat: false, keyCode: 18) else { return }
            localTypingEvent = event
            sendEvent(event)
            localTypingEvent = nil
        }
    }

    override func sendEvent(_ event: NSEvent) {
        if event.type == .keyDown || event.type == .keyUp {
            var row: [String: Any] = ["kind": "key", "down": event.type == .keyDown,
                    "characters": event.charactersIgnoringModifiers ?? "",
                    "flags": event.modifierFlags.rawValue, "active": isActive,
                    "keyWindow": keyWindow?.title ?? "", "mainWindow": mainWindow?.title ?? "",
                    "window": event.windowNumber]
            if isolatedProbe { row["fixtureGenerated"] = event === localTypingEvent }
            record(row)
        }
        if isolatedProbe && (event.type == .leftMouseDown || event.type == .leftMouseUp) {
            record(mouseReceipt(event, kind: "mouse"))
        }
        super.sendEvent(event)
    }
}

class ProbeWindow: NSWindow {
    override func sendEvent(_ event: NSEvent) {
        if isolatedRole == "--isolated-shared-editor" && (event.type == .leftMouseDown || event.type == .leftMouseUp) {
            record(mouseReceipt(event, kind: "windowMouse"))
        }
        super.sendEvent(event)
    }

    @objc func saveDocument(_ sender: Any?) {
        let text = (contentView as! NSTextView).string
        try! text.write(to: evidence.appendingPathComponent("saved.txt"), atomically: true, encoding: .utf8)
        record(["kind": "save", "text": text, "active": NSApp.isActive])
    }
}

class ProbeEditor: NSTextView {
    override func mouseDown(with event: NSEvent) {
        if isolatedProbe {
            record(["kind": "editorClick", "count": event.clickCount, "active": NSApp.isActive])
        }
        super.mouseDown(with: event)
    }
}

class Delegate: NSObject, NSApplicationDelegate {
    let window = ProbeWindow(contentRect: NSRect(x: 200, y: 200, width: 540, height: 280),
                          styleMask: [.titled, .closable], backing: .buffered, defer: false)
    let editor = ProbeEditor(frame: NSRect(x: 0, y: 0, width: 540, height: 280))
    var timer: Timer?

    func recordFocus(_ kind: String, changedApp: NSRunningApplication? = nil) {
        let frontmost = NSWorkspace.shared.frontmostApplication
        var row: [String: Any] = [
            "kind": kind, "active": NSApp.isActive, "key": window.isKeyWindow,
            "windowNumber": window.windowNumber, "ownKeyWindowNumber": NSApp.keyWindow?.windowNumber ?? -1,
            "frontmostPID": frontmost?.processIdentifier ?? -1,
            "frontmostBundleID": frontmost?.bundleIdentifier ?? ""
        ]
        if let changedApp {
            row["activatedPID"] = changedApp.processIdentifier
            row["activatedBundleID"] = changedApp.bundleIdentifier ?? ""
        }
        record(row)
    }

    func observeLocalFocus() {
        let notifications = NotificationCenter.default
        for (name, kind) in [(NSWindow.didResignKeyNotification, "lostKeyWindow"),
                             (NSWindow.didBecomeKeyNotification, "gainedKeyWindow")] {
            notifications.addObserver(forName: name, object: window, queue: .main) { _ in self.recordFocus(kind) }
        }
        for (name, kind) in [(NSApplication.didResignActiveNotification, "appResignedActive"),
                             (NSApplication.didBecomeActiveNotification, "appBecameActive")] {
            notifications.addObserver(forName: name, object: NSApp, queue: .main) { _ in self.recordFocus(kind) }
        }
        NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
        ) { notification in
            let app = notification.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
            self.recordFocus("workspaceActivated", changedApp: app)
        }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        switch isolatedRole {
        case "--isolated-a" where simulateTyping: window.title = "A 桌面验证 · 窗口内自动输入 1"
        case "--isolated-a":
            window.title = "A 桌面验证 · 请在此连续按 1，直到窗口关闭"
            window.subtitle = "看到本窗口即可开始。在白色输入区轻敲数字 1。"
        case "--isolated-b": window.title = "B 独立桌面验证"
        case "--isolated-shared-editor": window.title = "A 共享桌面编辑器验证"
        default: window.title = "Q4 Save Probe " + evidence.deletingLastPathComponent().lastPathComponent
        }
        editor.isRichText = false
        editor.string = isolatedRole == "--isolated-a" ? "" : "Q4 initial probe"
        editor.setAccessibilityIdentifier("q4-editor")
        window.contentView = editor
        window.makeFirstResponder(editor)
        let menu = NSMenu()
        let applicationItem = NSMenuItem()
        menu.addItem(applicationItem)
        let applicationMenu = NSMenu(title: "Save Probe")
        applicationMenu.addItem(withTitle: "Quit", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        applicationItem.submenu = applicationMenu
        let file = NSMenuItem(title: "File", action: nil, keyEquivalent: "")
        let fileMenu = NSMenu(title: "File")
        let save = NSMenuItem(title: "Save", action: #selector(ProbeWindow.saveDocument(_:)), keyEquivalent: "s")
        save.keyEquivalentModifierMask = [.command]
        // Nil targets exercise the ordinary document responder chain; explicit
        // target mode is the control condition, not a different injection route.
        save.target = CommandLine.arguments.dropFirst(2).first == "explicit" ? window : nil
        fileMenu.addItem(save)
        file.submenu = fileMenu
        menu.addItem(file)
        if isolatedProbe {
            let edit = NSMenuItem()
            let editMenu = NSMenu(title: "Edit")
            editMenu.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
            edit.submenu = editMenu
            menu.addItem(edit)
            if isolatedRole == "--isolated-a" || isolatedRole == "--isolated-shared-editor" {
                observeLocalFocus()
            } else {
                NotificationCenter.default.addObserver(forName: NSWindow.didResignKeyNotification,
                    object: window, queue: .main) { _ in record(["kind": "lostKeyWindow"]) }
            }
        }
        NSApp.mainMenu = menu
        window.makeKeyAndOrderFront(nil)
        if simulateTyping, let app = NSApp as? ProbeApplication {
            _ = Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { _ in
                app.typeOne(in: self.window, editor: self.editor)
            }
        }
        record(["kind": "ready", "title": window.title, "pid": ProcessInfo.processInfo.processIdentifier,
                "active": NSApp.isActive])
        var session = SecuritySessionId()
        var attributes = SessionAttributeBits()
        if isolatedProbe {
            guard SessionGetInfo(callerSecuritySession, &session, &attributes) == errSecSuccess,
                attributes.contains(.sessionHasGraphicAccess) else { exit(2) }
        }
        let deadline = ProcessInfo.processInfo.systemUptime + (isolatedProbe ? 300 : 90)
        timer = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { _ in
            if isolatedProbe {
                let state: [String: Any] = ["uid": getuid(), "session": session, "text": self.editor.string,
                    "key": self.window.isKeyWindow && NSApp.isActive,
                    "editorResponder": self.window.firstResponder === self.editor,
                    "clipboardChanges": NSPasteboard.general.changeCount, "uptime": ProcessInfo.processInfo.systemUptime]
                try! JSONSerialization.data(withJSONObject: state).write(
                    to: evidence.appendingPathComponent("state.json"), options: .atomic)
            }
            if FileManager.default.fileExists(atPath: evidence.appendingPathComponent("stop").path)
                || ProcessInfo.processInfo.systemUptime >= deadline {
                record(["kind": "exit"])
                NSApp.terminate(nil)
            }
        }
    }

}

let app = ProbeApplication.shared
let delegate = Delegate()
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
