// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import WebKit

// The page handles its own ordinary form submission and records browser events.
// Setup and observation run outside the SDK operation under test.
let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let app = NSApplication.shared
if CommandLine.arguments.contains("--menu") {
    let main = NSMenu()
    main.addItem(withTitle: "Probe", action: nil, keyEquivalent: "").submenu = NSMenu(title: "Probe")
    let edit = NSMenu(title: "Edit")
    edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
    main.addItem(withTitle: "Edit", action: nil, keyEquivalent: "").submenu = edit
    app.mainMenu = main
}

let config = WKWebViewConfiguration()
config.websiteDataStore = .nonPersistent()
let browser = WKWebView(frame: NSRect(x: 0, y: 0, width: 500, height: 350), configuration: config)
let window = NSWindow(contentRect: browser.frame, styleMask: [.titled, .closable], backing: .buffered, defer: false)
window.title = "WebKit edit probe"
window.contentView = browser
window.center()
window.orderBack(nil)
window.makeFirstResponder(browser)
browser.loadHTMLString("""
<!doctype html><meta charset="utf-8">
<style>body {font: 18px system-ui; padding: 20px} input, textarea, button {font: inherit}</style>
<form autocomplete="off">
<p><label for="ref">Reference</label> <input id="ref" name="Reference" spellcheck="false"></p>
<p><label for="dest">Destination</label> <input id="dest" name="Destination" spellcheck="false"></p>
<p><label for="notes">Notes</label> <textarea id="notes" name="Notes" spellcheck="false"></textarea></p>
<div hidden id="memo" contenteditable="true" role="textbox" aria-label="Memo"
     spellcheck="false" style="height:24px;overflow:auto"></div>
<button type="submit">Save ticket</button>
</form>
<script>
const form = document.forms[0], fields = form.elements, memo = document.getElementById("memo");
function values() {
    const result = Object.fromEntries(new FormData(form));
    if (!memo.hidden) result.Memo = memo.textContent;
    return result;
}
const nameOf = field => field === memo ? "Memo" : field.name || "";
const selected = field => field === memo
    ? (document.activeElement === memo ? getSelection().toString() : null)
    : [field.selectionStart, field.selectionEnd];
let events = [], saves = [], advances = [], advanceAt = 0, marked = "";
let keyTrace = null, previews = [];
for (const type of ["keydown", "beforeinput", "input", "keyup"]) {
    form.addEventListener(type, e => {
        if (keyTrace) keyTrace.push([type, nameOf(e.target), e.key ?? e.data, e.code || "", e.isTrusted]);
    }, true);
}
fields.Reference.addEventListener("keyup", e => {
    if (keyTrace && e.isTrusted && (e.key === "a" || e.key === "e")) previews.push(e.key);
});
form.addEventListener("compositionstart", e => { if (e.isTrusted) marked = nameOf(e.target); }, true);
form.addEventListener("compositionend", e => { if (e.isTrusted) marked = ""; }, true);
for (const type of ["beforeinput", "input", "compositionstart", "compositionupdate", "compositionend"]) {
    form.addEventListener(type, e => events.push({
        type, name: nameOf(e.target), text: e.data, value: e.target === memo ? memo.textContent : e.target.value,
        range: selected(e.target), trusted: e.isTrusted
    }), true);
}
// An editor with a fixed number of characters leaves as soon as it is full.
// Count visible characters independently of the SDK's Unicode encoding.
form.addEventListener("input", e => {
    if (!advanceAt || advances.length || e.target === fields.Reference) return;
    const name = nameOf(e.target), value = values()[name];
    const parts = new Intl.Segmenter("en", {granularity: "grapheme"}).segment(value);
    if ([...parts].length < advanceAt) return;
    fields.Reference.focus();
    fields.Reference.select();
    advances.push({name, value, active: nameOf(document.activeElement)});
});
form.addEventListener("submit", e => {
    e.preventDefault();
    saves.push(values());
});
function report(c) {
    const target = c.field === "Memo" ? memo : fields[c.field];
    if (c.reset) {
        keyTrace = c.traceKeys ? [] : null; previews = [];
        events = []; saves = []; advances = []; advanceAt = c.advanceAt || 0;
        fields.Reference.value = "LOCK-7";
        fields.Destination.value = fields.Notes.value = "Other";
        memo.hidden = target !== memo;
        if (target === memo) {
            memo.innerHTML = c.markup || "<div>lead</div><div>tail</div>";
            if (c.focused) { memo.focus(); getSelection().collapse(memo.lastChild.firstChild, 0); }
        } else {
            target.value = c.value;
            if (c.focused) target.focus();
            target.setSelectionRange(...c.selection);
        }
        // WebKit may focus a control as a side effect of setting its selection.
        if (!c.focused) {
            fields.Reference.focus();
            if (c.referenceEnd) fields.Reference.setSelectionRange(6, 6);
            else fields.Reference.select();
        }
    }
    return {seq: c.seq, ...(keyTrace ? {keyTrace, previews} : {}), values: values(), marked, advances, advanceAt, active: nameOf(document.activeElement),
            referenceSelection: [fields.Reference.selectionStart, fields.Reference.selectionEnd],
            selection: selected(target), renderedMemo: memo.innerText, markup: memo.innerHTML, events, saves};
}
</script>
""", baseURL: nil)

// The application owns preedit setup and the native control. The SDK never
// sees these commands and uses its regular Element or App input operation.
@MainActor func compose(_ operation: String) -> Bool {
    guard let responder = window.firstResponder,
        responder.responds(to: #selector(NSTextInputClient.setMarkedText(_:selectedRange:replacementRange:))),
        responder.responds(to: #selector(NSTextInputClient.insertText(_:replacementRange:))),
        responder.responds(to: #selector(NSTextInputClient.unmarkText))
    else { return false }
    let client: AnyObject = responder
    let current = NSRange(location: NSNotFound, length: 0)
    switch operation {
    case "caret", "mark":
        let selected = operation == "caret" ? NSRange(location: 2, length: 0) : NSRange(location: 0, length: 2)
        client.setMarkedText("拼音", selectedRange: selected, replacementRange: current)
    case "confirm": client.unmarkText()
    case "cancel": client.setMarkedText("", selectedRange: NSRange(location: 0, length: 0), replacementRange: current)
    case "insert": client.insertText("湖", replacementRange: current)
    default: return false
    }
    return true
}

let workspace = NSWorkspace.shared
let initialFront = workspace.frontmostApplication?.processIdentifier ?? -1
var changes = [pid_t]()
func observe(_ pid: pid_t) {
    if pid != initialFront && changes.last != pid { changes.append(pid) }
}
let observer = workspace.notificationCenter.addObserver(
    forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
) { note in
    if let active = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication {
        observe(active.processIdentifier)
    }
}
let expiry = ProcessInfo.processInfo.systemUptime + 180
let commandURL = directory.appendingPathComponent("command.json")
let timer = Timer.scheduledTimer(withTimeInterval: 0.025, repeats: true) { _ in
    if FileManager.default.fileExists(atPath: directory.appendingPathComponent("stop").path)
        || ProcessInfo.processInfo.systemUptime >= expiry {
        app.terminate(nil)
        return
    }
    observe(workspace.frontmostApplication?.processIdentifier ?? -1)
    guard !browser.isLoading, let data = try? Data(contentsOf: commandURL),
        let command = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
    else { return }
    try? FileManager.default.removeItem(at: commandURL)
    let supported = MainActor.assumeIsolated { (command["composition"] as? String).map { compose($0) } }
    browser.callAsyncJavaScript("return report(c)", arguments: ["c": command], in: nil, in: .page) { result in
        guard case .success(let raw) = result, var state = raw as? [String: Any] else { return }
        if let supported { state["client"] = supported }
        state["pid"] = getpid()
        state["initialFront"] = initialFront
        state["frontChanges"] = changes
        try? JSONSerialization.data(withJSONObject: state)
            .write(to: directory.appendingPathComponent("state.json"), options: .atomic)
    }
}
app.run()
