// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

if CommandLine.arguments[1] == "--inspect" {
    let pid = Int32(CommandLine.arguments[2])!
    let application = AXUIElementCreateApplication(pid)
    func attribute(_ node: AXUIElement, _ name: String) -> CFTypeRef? {
        var value: CFTypeRef?
        return AXUIElementCopyAttributeValue(node, name as CFString, &value) == .success ? value : nil
    }
    let windows = attribute(application, kAXWindowsAttribute) as? [AXUIElement] ?? []
    let pairs = windows.flatMap { window -> [(AXUIElement, [AXUIElement], AXUIElement)] in
        let peers = attribute(window, kAXChildrenAttribute) as? [AXUIElement] ?? []
        return peers.map { (window, peers, $0) }
    }
    guard let (window, peers, leaf) = pairs.first(where: { _, _, leaf in
        [kAXDescriptionAttribute, kAXTitleAttribute, kAXHelpAttribute].contains { attribute(leaf, $0) as? String == "Original surface" }
    }) else {
        FileHandle.standardError.write(Data("trusted=\(AXIsProcessTrusted()) windows=\(windows.count) peers=\(pairs.map { attribute($0.2, kAXRoleAttribute) as? String ?? "?" })\n".utf8))
        exit(3)
    }
    let position = attribute(leaf, kAXPositionAttribute) as! AXValue
    let extent = attribute(leaf, kAXSizeAttribute) as! AXValue
    var origin = CGPoint.zero, size = CGSize.zero
    guard AXValueGetValue(position, .cgPoint, &origin), AXValueGetValue(extent, .cgSize, &size) else { exit(4) }
    var results = [String: Any]()
    for (name, source) in [("system", AXUIElementCreateSystemWide()), ("application", application),
                           ("window", window), ("leaf", leaf)] {
        var hit: AXUIElement?
        let status = AXUIElementCopyElementAtPosition(source, Float(origin.x + size.width / 2),
                                                       Float(origin.y + size.height / 2), &hit)
        let relation = hit.map { hit -> String in
            if CFEqual(hit, leaf) { return "original" }
            if CFEqual(hit, window) { return "window" }
            let owner = attribute(hit, kAXWindowAttribute)
            if windows.contains(where: { peer in
                !CFEqual(peer, window) && (CFEqual(peer, hit) || owner.map { CFEqual(peer, $0) } == true)
            }) {
                return "siblingWindow"
            }
            return "other"
        } ?? "none"
        results[name] = ["status": status.rawValue, "relation": relation]
    }
    results["peers"] = peers.map { ["role": attribute($0, kAXRoleAttribute) as? String ?? "",
                                    "label": attribute($0, kAXDescriptionAttribute) as? String ?? ""] }
    results["leafFrame"] = [origin.x, origin.y, size.width, size.height]
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: results))
    exit(0)
}

let folder = URL(fileURLWithPath: CommandLine.arguments[1])
let title = CommandLine.arguments[2]
let exposed = 0.28...0.38
var mode = "exact"
var downs = 0, ups = 0, wrong = 0, selections = 0

final class ProbeWindow: NSWindow {
    override func setAccessibilityMain(_ flag: Bool) {
        super.setAccessibilityMain(flag)
        if flag {
            selections += 1
            if mode == "window-covered-replaced", target.superview != nil {
                neighbor.frame = target.frame
                target.removeFromSuperview()
                neighbor.setAccessibilityLabel("Original surface")
            }
        }
    }
    override func accessibilityHitTest(_ point: NSPoint) -> Any? {
        if ["coarse", "coarse-cover", "transparent-pass", "transparent-intercept", "window-covered-transparent"].contains(mode) { return self }
        let position = target.convert(convertPoint(fromScreen: point), from: nil)
        if ["partial", "coarse-island", "cover"].contains(mode), target.bounds.contains(position) {
            if mode != "cover" && exposed.contains(position.x / target.bounds.width) { return target }
            return mode == "coarse-island" ? self : neighbor
        }
        return super.accessibilityHitTest(point)
    }
}
final class Target: NSView {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) { downs += 1 }
    override func mouseUp(with event: NSEvent) { ups += 1 }
}
final class Neighbor: NSView {
    override func hitTest(_ point: NSPoint) -> NSView? {
        let local = convert(point, from: superview)
        if ["partial", "coarse-island"].contains(mode) && exposed.contains(local.x / bounds.width) { return nil }
        return super.hitTest(point)
    }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) { wrong += 1 }
}
// Both transparent modes have the same physical view, AX tree and pixels.
// Only the target application's private mouse hit test changes.
final class TransparentOverlay: NSView {
    override func hitTest(_ point: NSPoint) -> NSView? {
        ["transparent-intercept", "window-covered-transparent"].contains(mode) ? super.hitTest(point) : nil
    }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) { wrong += 1 }
}
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let window = ProbeWindow(contentRect: NSRect(x: 150, y: 290, width: 340, height: 200),
                         styleMask: [.titled, .closable], backing: .buffered, defer: false)
window.title = title
let target = Target(frame: NSRect(x: 34, y: 40, width: 150, height: 70))
let separate = NSRect(x: 205, y: 40, width: 95, height: 70)
let neighbor = Neighbor(frame: separate)
for (view, label) in [(target as NSView, "Original surface"), (neighbor as NSView, "Separate surface")] {
    view.setAccessibilityElement(true)
    view.setAccessibilityRole(.group)
    view.setAccessibilityLabel(label)
    window.contentView!.addSubview(view)
}
if CommandLine.arguments.contains("--transparent") {
    let overlay = TransparentOverlay(frame: target.frame)
    overlay.setAccessibilityElement(false)
    window.contentView!.addSubview(overlay)
}
window.orderBack(nil)
let coveringWindow = NSWindow(contentRect: window.contentLayoutRect, styleMask: [.titled], backing: .buffered, defer: true)
coveringWindow.title = title + " covering window"
coveringWindow.setFrame(window.frame, display: false)
let coveringView = Neighbor(frame: coveringWindow.contentView!.bounds)
coveringView.setAccessibilityElement(true)
coveringView.setAccessibilityRole(.group)
coveringView.setAccessibilityLabel("Covering window surface")
coveringWindow.contentView!.addSubview(coveringView)
let timer = Timer.scheduledTimer(withTimeInterval: 0.03, repeats: true) { _ in
    let file = folder.appendingPathComponent("mode")
    let previous = mode
    if let current = try? String(contentsOf: file, encoding: .utf8) { mode = current }
    switch mode {
    case "stop": app.terminate(nil)
    case "partial", "coarse-island", "cover", "coarse-cover", "window-covered-conflict": neighbor.frame = target.frame
    case "window-covered-replaced": if target.superview != nil { neighbor.frame = separate }
    case "removed": target.removeFromSuperview()
    default: neighbor.frame = separate
    }
    if mode.hasPrefix("window-covered"), mode != previous {
        coveringWindow.order(.above, relativeTo: window.windowNumber)
    } else if !mode.hasPrefix("window-covered"), coveringWindow.isVisible {
        coveringWindow.orderOut(nil)
    }
    let viewFrame = window.convertToScreen(target.convert(target.bounds, to: nil))
    let state: [String: Any] = [
        "pid": getpid(), "front": NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1,
        "mode": mode, "downs": downs, "ups": ups, "wrong": wrong, "selections": selections,
        "originalPresent": target.superview != nil,
        "targetRect": [(viewFrame.minX - window.frame.minX) / window.frame.width, (window.frame.maxY - viewFrame.maxY) / window.frame.height,
                       viewFrame.width / window.frame.width, viewFrame.height / window.frame.height]
    ]
    try? JSONSerialization.data(withJSONObject: state).write(to: folder.appendingPathComponent("state.json"), options: .atomic)
}
app.run()
