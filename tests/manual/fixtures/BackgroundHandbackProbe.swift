// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

final class Choice: NSButton {
    override func accessibilityActionNames() -> [NSAccessibility.Action] { [.press, .showMenu] }
    override func accessibilityPerformShowMenu() -> Bool { true }
}

final class PromotingField: NSTextField {
    var onFocus: (() -> Void)?

    override func becomeFirstResponder() -> Bool {
        guard super.becomeFirstResponder() else { return false }
        onFocus?()
        return true
    }
}

// Emulate an application that orders itself front on *every* local activation.
// Recording inside the receiver catches even a brief inactive interval hidden
// between two samples of AXFrontmost.
final class HandbackProbe: NSApplication, NSApplicationDelegate {
    let output = URL(fileURLWithPath: CommandLine.arguments[1]).appendingPathComponent("state.json")
    let mode = CommandLine.arguments[2]
    lazy var window = NSWindow(contentRect: .init(x: 260, y: 220, width: 380, height: 200),
                              styleMask: [.titled, .closable], backing: .buffered, defer: false)
    lazy var field = NSTextField(frame: .init(x: 20, y: 125, width: 300, height: 24))
    lazy var receiver = PromotingField(frame: .init(x: 20, y: 85, width: 300, height: 24))
    var events = [[String: Any]]()
    var front: pid_t { NSWorkspace.shared.frontmostApplication?.processIdentifier ?? 0 }
    var document: NSWindow?
    var switching = false

    override func isAccessibilityFrontmost() -> Bool {
        // Some providers always report false but publish both AX notifications.
        mode == "report" ? false : super.isAccessibilityFrontmost()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        window.title = "Background handback probe"
        field.stringValue = "Initial"
        window.contentView!.addSubview(field)
        if mode == "field" || mode == "insert" {
            receiver.stringValue = "Receiver"
            receiver.onFocus = { [weak self] in
                guard let self, !self.switching else { return }
                self.switching = true
                self.record("focus")
                DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(5)) { self.promote() }
            }
            window.contentView!.addSubview(receiver)
        }
        let semantic = ["press", "effect", "slow", "late"].contains(mode)
        if mode == "dialog" {
            document = NSWindow(contentRect: .init(x: 80, y: 110, width: 480, height: 300),
                                styleMask: [.titled], backing: .buffered, defer: false)
            document?.title = "Document"
            document?.orderFront(nil)
            window.setAccessibilitySubrole(.dialog)
        }
        let button = (semantic || mode == "dialog" ? Choice.self : NSButton.self).init(frame: .zero)
        button.title = "Count"
        button.target = self
        button.action = #selector(pressed)
        if semantic { button.setButtonType(.radio) }
        button.frame = NSRect(x: 20, y: 30, width: 130, height: 30)
        window.contentView!.addSubview(button)
        window.orderFront(nil)
        window.makeFirstResponder(field)
        Timer.scheduledTimer(timeInterval: 0.04, target: self, selector: #selector(publish), userInfo: nil, repeats: true)
    }

    func record(_ name: String) {
        events.append(["name": name, "active": isActive, "front": front,
                       "monotonicNs": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)])
    }

    func applicationDidResignActive(_ notification: Notification) { record("inactive") }

    @objc func publish() {
        if mode == "key", !switching,
           FileManager.default.fileExists(atPath: output.deletingLastPathComponent().appendingPathComponent("switch").path) {
            switching = true
            promote()
        }
        if mode == "report", !switching,
           FileManager.default.fileExists(atPath: output.deletingLastPathComponent().appendingPathComponent("resign").path) {
            switching = true
            // deactivate() is a no-op when a different app owns the system
            // foreground. Deliver a genuine local resignation to AppKit.
            if let event = NSEvent.otherEvent(
                with: .appKitDefined, location: .zero, modifierFlags: [],
                timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: 0, context: nil,
                subtype: NSEvent.EventSubtype.applicationDeactivated.rawValue, data1: 0, data2: 0
            ) { postEvent(event, atStart: true) }
        }
        let state: [String: Any] = ["events": events, "front": front, "active": isActive,
                                    "text": field.stringValue, "receiver": receiver.stringValue]
        try! JSONSerialization.data(withJSONObject: state).write(to: output, options: .atomic)
    }

    func promote() {
        record("request")
        // activate() alone can be a no-op while locally active.
        activate(ignoringOtherApps: true)
    }

    @objc func pressed() {
        // A tracking button consumes its mouse-up inside mouseDown.
        if currentEvent?.type == .leftMouseUp { record("up") }
        record("press")
        if events.filter({ $0["name"] as? String == "press" }).count != 2 { return }
        if mode == "effect" {
            // The second client reuses local activity and does no preparation.
            DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(15)) { self.promote() }
        } else if mode == "dialog" {
            window.orderOut(nil)
            document?.makeKey()
            DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(10)) { self.promote() }
        }
    }

    override func sendEvent(_ event: NSEvent) {
        switch event.type {
        case .appKitDefined where event.subtype == .applicationActivated && front != getpid():
            record("local")
            if mode == "keyBusy" {
                // Cold AppKit startup can block AX while the local event is
                // being handled. The queued promotion then races the first key.
                Thread.sleep(forTimeInterval: 0.43)
            }
            if mode == "slow" || mode == "late" {
                // Keep the AX server responsive while local activation is queued.
                let delay = mode == "slow" ? 860 : 110
                DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(delay)) {
                    super.sendEvent(event)
                    self.record("ready")
                    if self.mode == "late" {
                        DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(15)) { self.promote() }
                    }
                }
                return
            }
            if !["quiet", "effect", "dialog", "keyEffect", "field", "insert", "report"].contains(mode) {
                let delay = mode == "keyLate" ? 220 : 15
                DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(delay)) { self.promote() }
            }
        case .appKitDefined where event.subtype == .applicationActivated: record("front")
        case .appKitDefined where event.subtype == .applicationDeactivated: record("resign")
        case .leftMouseDown: record("down")
        case .keyDown: record("key")
        case .keyUp: record("release")
        default: break
        }
        super.sendEvent(event)
        // The same call can see one promotion during local preparation
        // and a separate one inside the business key handler.
        if event.type == .keyDown,
           (mode == "keyEffect" && field.stringValue == "xx") || (mode == "twoPromotions" && field.stringValue == "x") {
            promote()
        }
    }
}

let app = HandbackProbe.shared as! HandbackProbe
app.setActivationPolicy(.regular)
app.delegate = app
app.run()
