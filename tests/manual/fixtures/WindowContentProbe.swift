// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

let directory = URL(fileURLWithPath: CommandLine.arguments[1])
let title = CommandLine.arguments[2]
let app = NSApplication.shared
app.setActivationPolicy(.accessory)

final class ImageCell: NSView {
    var downs = 0
    var ups = 0
    var frontAtEvent = [pid_t]()
    var onRelease: (() -> Void)?
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) {
        downs += 1
        frontAtEvent.append(NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1)
    }
    override func mouseUp(with event: NSEvent) {
        ups += 1
        frontAtEvent.append(NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1)
        onRelease?()
    }
}

final class SparseWindow: NSWindow {
    let branch = NSView()
    let layout = NSView()
    let icon = ImageCell(frame: NSRect(x: 12, y: 12, width: 24, height: 24))
    let poster = ImageCell(frame: NSRect(x: 64, y: 8, width: 210, height: 170))
    var mode = "sparse"
    override func accessibilityChildren() -> [Any]? { ["ordinary", "partial-web"].contains(mode) ? [branch] : [] }
    override func accessibilityHitTest(_ point: NSPoint) -> Any? {
        if mode == "empty" { return self }
        let location = convertPoint(fromScreen: point)
        if let leaf = [icon, poster].first(where: { $0.frame.contains(location) }) { return leaf }
        return mode == "separate" ? self : branch
    }

    func display(_ mode: String) {
        self.mode = mode
        switch mode {
        case "nested": branch.setAccessibilityRole(.sheet)
        case "partial-web": branch.setAccessibilityRole(NSAccessibility.Role(rawValue: "AXWebArea"))
        default: branch.setAccessibilityRole(.group)
        }
        icon.frame = mode == "separate" ? NSRect(x: 30, y: 10, width: 70, height: 65)
                                       : NSRect(x: 12, y: 12, width: 24, height: 24)
        poster.frame = mode == "separate" ? NSRect(x: 175, y: 8, width: 100, height: 170)
                                         : NSRect(x: 64, y: 8, width: 210, height: 170)
        for (leaf, suffix) in [(icon, " icon"), (poster, " poster")] {
            leaf.setAccessibilityParent(mode == "separate" ? self as Any : branch)
            leaf.setAccessibilityLabel(["anonymous", "dismiss"].contains(mode) ? "" : title + suffix)
        }
        if mode == "flattened" { icon.setAccessibilityParent(layout) }
    }

    init(_ name: String) {
        super.init(contentRect: NSRect(x: 160, y: 340, width: 300, height: 190),
                   styleMask: [.titled], backing: .buffered, defer: false)
        title = name
        contentView = branch
        branch.setAccessibilityElement(true)
        branch.setAccessibilityRole(.group)
        branch.setAccessibilityParent(self)
        layout.setAccessibilityElement(true)
        layout.setAccessibilityRole(.group)
        layout.setAccessibilityParent(branch)
        for (view, label) in [(icon, name + " icon"), (poster, name + " poster")] {
            view.setAccessibilityElement(true)
            view.setAccessibilityRole(.image)
            view.setAccessibilityLabel(label)
            view.setAccessibilityParent(branch)
            branch.addSubview(view)
        }
        branch.setAccessibilityChildren([icon, poster])
    }
}

let target = SparseWindow(title)
let sibling = SparseWindow(title + " sibling")
var dismissals = 0
target.icon.onRelease = {
    guard let owner = target.sheetParent else { return }
    owner.endSheet(target)
    target.orderOut(nil)
    dismissals += 1
}
target.orderBack(nil)
var previous = ""
let expiry = ProcessInfo.processInfo.systemUptime + 120
func update() {
    let mode = (try? String(contentsOf: directory.appendingPathComponent("mode"), encoding: .utf8)) ?? "sparse"
    if mode != previous {
        target.display(mode)
        switch mode {
        case "foreign-child": target.branch.setAccessibilityChildren([target.icon, target.poster, sibling.icon])
        case "partial-web": target.branch.setAccessibilityChildren([target.icon])
        default: target.branch.setAccessibilityChildren([target.icon, target.poster])
        }
        if mode == "covered" {
            sibling.order(.above, relativeTo: target.windowNumber)
        } else if mode == "dismiss" {
            target.orderOut(nil)
            sibling.orderBack(nil)
            sibling.beginSheet(target)
        } else if mode != "stop" {
            sibling.orderOut(nil)
        }
        previous = mode
    }
    let data: [String: Any] = ["mode": mode, "pid": getpid(),
        "front": NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1,
        "targetFrontAtEvent": target.icon.frontAtEvent,
        "attached": target.sheetParent != nil, "dismissals": dismissals,
        "ownerVisible": sibling.isVisible, "targetVisible": target.isVisible,
        "target": [target.icon.downs, target.icon.ups], "poster": [target.poster.downs, target.poster.ups],
        "sibling": [sibling.icon.downs, sibling.icon.ups, sibling.poster.downs, sibling.poster.ups]]
    try? JSONSerialization.data(withJSONObject: data).write(to: directory.appendingPathComponent("state.json"),
                                                           options: .atomic)
    if mode == "stop" || ProcessInfo.processInfo.systemUptime > expiry { app.terminate(nil) }
}
let timer = Timer.scheduledTimer(withTimeInterval: 0.04, repeats: true) { _ in update() }
update()
app.run()
