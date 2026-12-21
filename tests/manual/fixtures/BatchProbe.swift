// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import WebKit

// Independent submit and click counts. The receipt code appears in the UI only after this submission.
let args = CommandLine.arguments
let directory = URL(fileURLWithPath: args[1], isDirectory: true)
let web = args[3] == "web"
let checked = args[4] == "on"
let delay = Int(args[5])!
let code = String(UUID().uuidString.prefix(8))
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let workspace = NSWorkspace.shared
let original = workspace.frontmostApplication?.processIdentifier ?? -1
var activations = [pid_t]()
var resignations = 0
let resignObserver = NotificationCenter.default.addObserver(
    forName: NSApplication.didResignActiveNotification, object: app, queue: .main
) { _ in resignations += 1 }
// Keep an application-side witness independent of SDK dispatch and observation.
var inputs = [[String: Any]]()
var callbacks = [[String: Any]]()
func witness(_ action: String) {
    callbacks.append(["action": action, "active": app.isActive,
                      "front": workspace.frontmostApplication?.processIdentifier ?? -1])
}
let inputMonitor = NSEvent.addLocalMonitorForEvents(matching: [.keyDown, .keyUp, .leftMouseDown, .leftMouseUp]) { event in
    let key = event.type == .keyDown || event.type == .keyUp
    inputs.append(["type": event.type.rawValue, "key": key ? Int(event.keyCode) : -1, "time": event.timestamp,
                   "receiver": receiver(), "keyWindow": window.isKeyWindow,
                   "active": app.isActive, "front": workspace.frontmostApplication?.processIdentifier ?? -1])
    return event
}
let observer = workspace.notificationCenter.addObserver(
    forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
) { note in
    if let active = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication {
        activations.append(active.processIdentifier)
    }
}

let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 560, height: 290),
                      styleMask: [.titled, .closable], backing: .buffered, defer: false)
window.title = args[2]
let view = window.contentView!
let reference = NSTextField(string: "LOCK-7")
let destination = NSTextField(string: "")
let express = NSButton(checkboxWithTitle: "Express", target: nil, action: nil)
let receipt = NSTextField(labelWithString: "Saved DEADBEEF old on")
var submits = [[String: Any]]()
var toggles = 0

func receiver() -> String {
    guard let responder = window.firstResponder else { return "none" }
    if responder === reference || responder === reference.currentEditor() { return "reference" }
    if responder === destination || responder === destination.currentEditor() { return "destination" }
    return String(describing: type(of: responder))
}

func formValues() -> [String: Any] {
    ["reference": reference.stringValue, "destination": destination.stringValue, "checked": express.state == .on]
}

final class Form: NSObject, WKScriptMessageHandler {
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        if let action = message.body as? String { witness(action) }
    }
    @objc func change() {
        witness("toggle")
        toggles += 1
    }
    @objc func submit() {
        witness("submit")
        submits.append(formValues())
        let message = "Saved \(code) \(destination.stringValue) \(express.state == .on ? "on" : "off")"
        if delay >= 0 {
            DispatchQueue.main.asyncAfter(deadline: .now() + .milliseconds(delay)) { receipt.stringValue = message }
        }
    }
}

let delegate = Form()
let configuration = WKWebViewConfiguration()
configuration.websiteDataStore = .nonPersistent()
configuration.userContentController.add(delegate, name: "probe")
let browser = web ? WKWebView(frame: view.bounds, configuration: configuration) : nil
if let browser {
    window.contentView = browser
    window.makeFirstResponder(browser)
    browser.loadHTMLString("""
        <!doctype html><meta charset=utf-8>
        <style>body{padding: 16px; font: 18px system-ui} input,button{font:inherit}</style>
        <form id=card autocomplete=off>
        <p><label>Reference <input id=adjacent value="LOCK-7" spellcheck=false></label></p>
        <p><label>Destination <input id=dest spellcheck=false></label></p>
        <label><input type=checkbox id=express \(checked ? "checked" : "")>Express</label>
        <button type=submit>Save cargo</button>
        <p role=status aria-label="Receipt" id=receipt>Saved DEADBEEF old on</p>
        </form>
        <script>
        const log = {submits: [], toggles: 0, pageKeys: [], pageReceivers: []}
        for (const kind of ["focusin", "mousedown", "click", "keydown", "input"]) {
            document.addEventListener(kind, e => log.pageReceivers.push([kind, e.target.id, e.key || ""]))
        }
        document.addEventListener("keydown", e => log.pageKeys.push(e.key))
        const fields = () => ({reference: adjacent.value, destination: dest.value, checked: express.checked})
        express.addEventListener("change", () => {
            log.toggles++
            window.webkit.messageHandlers.probe.postMessage("toggle")
        })
        card.onsubmit = event => {
            event.preventDefault()
            const order = fields()
            log.submits.push(order)
            window.webkit.messageHandlers.probe.postMessage("submit")
            const message = "Saved \(code) " + order.destination + (order.checked ? " on" : " off")
            if (\(delay) >= 0) setTimeout(() => receipt.textContent = message, \(delay))
        }
        adjacent.focus()
        adjacent.select()
        function sample() {
            return {...log, ...fields(), status: receipt.textContent, focus: document.activeElement.id}
        }
        </script>
        """, baseURL: nil)
} else {
    for (index, pair) in [("Reference", reference), ("Destination", destination)].enumerated() {
        let (name, field) = pair
        let label = NSTextField(labelWithString: name)
        let y = 225 - 50 * index
        label.frame = NSRect(x: 28, y: y, width: 110, height: 24)
        field.frame = NSRect(x: 150, y: y, width: 350, height: 25)
        field.setAccessibilityLabel(name)
        view.addSubview(label)
        view.addSubview(field)
    }
    express.state = checked ? .on : .off
    express.target = delegate
    express.action = #selector(Form.change)
    express.frame = NSRect(x: 150, y: 120, width: 120, height: 24)
    let button = NSButton(title: "Save cargo", target: delegate, action: #selector(Form.submit))
    button.frame = NSRect(x: 350, y: 120, width: 150, height: 32)
    receipt.frame = NSRect(x: 28, y: 50, width: 475, height: 26)
    receipt.setAccessibilityLabel("Receipt")
    for control in [express, button, receipt] { view.addSubview(control) }
    // A programmatic window has no nib-defined Tab order.
    reference.nextKeyView = destination
    destination.nextKeyView = express
    express.nextKeyView = button
    button.nextKeyView = reference
    window.initialFirstResponder = reference
    window.makeFirstResponder(reference)
    reference.selectText(nil)
}
window.center()
window.orderBack(nil)

func record(_ state: [String: Any]) {
    var result = state
    result["code"] = code
    result["front"] = workspace.frontmostApplication?.processIdentifier ?? -1
    result["original"] = original
    result["pid"] = getpid()
    result["activations"] = activations
    result["resignations"] = resignations
    result["callbacks"] = callbacks
    result["inputs"] = inputs
    result["active"] = app.isActive
    result["receiver"] = receiver()
    let data = try! JSONSerialization.data(withJSONObject: result)
    try! data.write(to: directory.appendingPathComponent("state.json"), options: .atomic)
}

// Sampling is external to the script. No polling in the page while the SDK is working.
let end = ProcessInfo.processInfo.systemUptime + 90
let request = directory.appendingPathComponent("sample")
var reading = false
let timer = Timer.scheduledTimer(withTimeInterval: 0.04, repeats: true) { _ in
    if ProcessInfo.processInfo.systemUptime > end { app.terminate(nil) }
    guard !reading, FileManager.default.fileExists(atPath: request.path) else { return }
    func finish(_ report: [String: Any]) {
        try? FileManager.default.removeItem(at: request)
        record(report)
    }
    if let browser {
        guard !browser.isLoading else { return }
        reading = true
        browser.evaluateJavaScript("sample()") { sample, _ in
            reading = false
            if let value = sample as? [String: Any] { finish(value) }
        }
    } else {
        var report = formValues()
        report["submits"] = submits
        report["toggles"] = toggles
        report["status"] = receipt.stringValue
        finish(report)
    }
}
app.run()
