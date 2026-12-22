// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import AppKit

final class SearchField: NSTextView {
    private(set) var submitted = 0
    private(set) var changes = 0
    private(set) var lastText = ""
    override func didChangeText() {
        super.didChangeText()
        if !string.isEmpty { changes += 1 }
    }
    override func keyDown(with event: NSEvent) {
        if event.keyCode == 36 {
            submitted += 1
            lastText = string
            string = ""
        } else {
            super.keyDown(with: event)
        }
    }
}

let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let area = NSScreen.screens[0].visibleFrame
let window = NSWindow(contentRect: NSRect(x: area.minX + 120, y: area.minY + 110, width: 420, height: 165),
                      styleMask: [.titled, .closable], backing: .buffered, defer: false)
window.title = CommandLine.arguments[2]
let search = SearchField(frame: NSRect(x: 30, y: 30, width: 340, height: 32))
search.backgroundColor = NSColor(srgbRed: 30.0 / 255, green: 144.0 / 255, blue: 1, alpha: 1)
search.isRichText = false
search.isAutomaticTextReplacementEnabled = false
search.setAccessibilityLabel("Search field")
let neighbor = NSTextView(frame: NSRect(x: 30, y: 90, width: 340, height: 32))
neighbor.string = "neighbor"
neighbor.setAccessibilityLabel("Neighbor field")
window.contentView!.addSubview(neighbor)
window.contentView!.addSubview(search)
window.initialFirstResponder = neighbor
window.makeFirstResponder(neighbor)
window.orderBack(nil)
let start = Date()
Timer.scheduledTimer(withTimeInterval: 0.025, repeats: true) { _ in
    if FileManager.default.fileExists(atPath: output.appendingPathComponent("stop").path)
        || Date().timeIntervalSince(start) > 600 { exit(0) }
    let state: [String: Any] = [
        "text": search.string, "neighbor": neighbor.string, "lastText": search.lastText,
        "changes": search.changes, "submitted": search.submitted,
        "selected": window.firstResponder === search ? "search" : "other"
    ]
    try? JSONSerialization.data(withJSONObject: state).write(to: output.appendingPathComponent("search.json"), options: .atomic)
}
app.run()
