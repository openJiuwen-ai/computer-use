// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// With System Settings open to the Accessibility permissions list:
// swift tests/manual/macos_passive_table_read.swift .venv/bin/python '辅助功能'
// The panel must contain more rows than fit on screen. Only its scroll position is changed.
import AppKit
import ApplicationServices

enum ProbeError: Error { case usage, missingPanel, missingScrollBar, noScrollableRange, incompleteRead, viewportMoved }

func attribute(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success else { return nil }
    return value
}

func rightScrollBar(in window: AXUIElement) -> AXUIElement? {
    var pending = [window], bars = [(CGFloat, AXUIElement)]()
    while let element = pending.popLast() {
        let role = attribute(element, kAXRoleAttribute) as? String
        if role == kAXScrollAreaRole, let bar = attribute(element, kAXVerticalScrollBarAttribute),
            CFGetTypeID(bar) == AXUIElementGetTypeID()
        {
            let scrollBar = unsafeDowncast(bar, to: AXUIElement.self)
            if let value = attribute(scrollBar, kAXPositionAttribute), CFGetTypeID(value) == AXValueGetTypeID() {
                var point = CGPoint.zero
                if AXValueGetValue(unsafeDowncast(value, to: AXValue.self), .cgPoint, &point) {
                    bars.append((point.x, scrollBar))
                }
            }
        }
        // The monitor itself must never realize a row or a cell.
        if ![kAXTableRole, kAXOutlineRole, kAXListRole, kAXRowRole, kAXCellRole].contains(role ?? "") {
            pending += attribute(element, kAXChildrenAttribute) as? [AXUIElement] ?? []
        }
    }
    return bars.max { $0.0 < $1.0 }?.1
}

func run(python: String, title: String) throws {
    guard let settings = NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.systempreferences").first,
        let windows = attribute(AXUIElementCreateApplication(settings.processIdentifier), kAXWindowsAttribute)
            as? [AXUIElement],
        let window = windows.first(where: { attribute($0, kAXTitleAttribute) as? String == title })
    else { throw ProbeError.missingPanel }
    guard let bar = rightScrollBar(in: window) else { throw ProbeError.missingScrollBar }
    func position() -> Double? { (attribute(bar, kAXValueAttribute) as? NSNumber)?.doubleValue }
    guard let original = position(),
        AXUIElementSetAttributeValue(bar, kAXValueAttribute as CFString, NSNumber(value: 0.55)) == .success
    else { throw ProbeError.noScrollableRange }
    defer { _ = AXUIElementSetAttributeValue(bar, kAXValueAttribute as CFString, NSNumber(value: original)) }
    Thread.sleep(forTimeInterval: 0.7)
    guard let start = position(), start > 0, start < 1 else { throw ProbeError.noScrollableRange }

    let read = Process()
    read.executableURL = URL(fileURLWithPath: python)
    read.environment = ProcessInfo.processInfo.environment.merging([
        "COMPUTER_USE_MACOS_DRIVER": "parent", "COMPUTER_USE_POINTER": "0"
    ]) { _, testValue in testValue }
    read.arguments = ["-c", """
        import sys
        from computer_use import Computer
        with Computer(allow_global_input=False) as computer:
            windows = computer.list_windows(app_name=sys.argv[2]).windows
            window, = [w for w in windows if w.title == sys.argv[1]]
            app = computer.app(window.app_id)
            for view in ("tree", "image", "both", "tree"):
                obs = app.read(view=view, window=None if view == "both" else window.window_ref,
                               full=True, allow_foreground=False)
                if view != "image":
                    assert obs.text.count("[ ]") + obs.text.count("[x]") >= 3, "missing list contents"
                if view != "tree":
                    assert obs.screenshot, "missing image"
        """, title, settings.localizedName ?? "System Settings"]
    try read.run()
    var changes = 0, previous = start, lostSample = false
    repeat {
        if let current = position() {
            if current != previous { changes += 1; previous = current }
        } else {
            lostSample = true
        }
        Thread.sleep(forTimeInterval: 0.005)
    } while read.isRunning
    read.waitUntilExit()
    guard read.terminationStatus == 0, !lostSample else { throw ProbeError.incompleteRead }
    print("Observed scrollbar changes during SDK reads:", changes)
    guard changes == 0, position() == start else { throw ProbeError.viewportMoved }
}

do {
    guard CommandLine.arguments.count == 3 else { throw ProbeError.usage }
    try run(python: CommandLine.arguments[1], title: CommandLine.arguments[2])
} catch {
    FileHandle.standardError.write(Data("Passive table read failed: \(error)\n".utf8))
    exit(1)
}
