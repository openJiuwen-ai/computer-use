// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices

// Launch an isolated Chrome profile without requesting activation. Put an
// opaque non-activating panel immediately above that one browser window.
// Observe only identities/positions, never the contents of the user's app.
let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let page = CommandLine.arguments[2]
let token = CommandLine.arguments[3]
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let workspace = NSWorkspace.shared
let previouslyRunning = Set(workspace.runningApplications.map(\.processIdentifier))
let initialFront = workspace.frontmostApplication
var front = initialFront?.processIdentifier
var returnedSetupActivation = false
let system = AXUIElementCreateSystemWide()

func focusedElement() -> CFTypeRef? {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(system, kAXFocusedUIElementAttribute as CFString, &value) == .success ? value : nil
}

let marker = output.appendingPathComponent("measure")
var changes = 0, samples = 0, focusChanges = 0, cursorChanges = 0, uncovered = 0
var tracking = false
var reference: CFTypeRef?
var mouse = NSEvent.mouseLocation
func activity() -> UInt64 {
    [CGEventType.keyDown, .leftMouseDown, .rightMouseDown, .mouseMoved, .leftMouseDragged, .scrollWheel]
        .reduce(0) { $0 &+ UInt64(CGEventSource.counterForEventType(.hidSystemState, eventType: $1)) }
}
var initialActivity: UInt64 = 0
let observer = workspace.notificationCenter.addObserver(
    forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
) { n in
    if tracking, let current = n.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication,
       current.processIdentifier != front { changes += 1 }
}
var browser: NSRunningApplication?
var panel: NSPanel?
var startupError: String?
let native = page.hasSuffix(".app")
let launch = NSWorkspace.OpenConfiguration()
launch.activates = false
launch.createsNewApplicationInstance = true
launch.arguments = native ? [output.path, token + "|native|"] : [
    "--user-data-dir=\(output.path)/profile", "--no-first-run", "--no-default-browser-check",
    "--disable-background-networking", "--disable-sync", "--disable-extensions",
    "--window-size=920,690", "--window-position=140,95", "--force-renderer-accessibility",
    "--app=" + page + "#" + token
]
workspace.openApplication(
    at: URL(fileURLWithPath: native ? page : "/Applications/Google Chrome.app"), configuration: launch
) { process, error in
    if let process, !previouslyRunning.contains(process.processIdentifier) {
        browser = process
    } else {
        startupError = error?.localizedDescription ?? "The test target did not create a new application instance"
    }
}

func rect(_ item: [String: Any]) -> CGRect? {
    guard let value = item[kCGWindowBounds as String] as? NSDictionary else { return nil }
    return CGRect(dictionaryRepresentation: value)
}

let start = Date()
let timer = Timer.scheduledTimer(withTimeInterval: 0.04, repeats: true) { _ in
    if FileManager.default.fileExists(atPath: output.appendingPathComponent("stop").path)
        || Date().timeIntervalSince(start) > 600 {
        panel?.orderOut(nil)
        browser?.terminate()
        app.terminate(nil)
        return
    }
    var state: [String: Any] = ["ready": false]
    if let error = startupError { state["error"] = error }
    if let pid = browser?.processIdentifier,
       let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]],
       let index = windows.firstIndex(where: {
           $0[kCGWindowOwnerPID as String] as? pid_t == pid &&
           ($0[kCGWindowName as String] as? String ?? "").contains(token + "|")
       }),
       let id = windows[index][kCGWindowNumber as String] as? Int,
       let frame = rect(windows[index]), let screen = NSScreen.screens.first {
        if panel == nil {
            let cover = NSPanel(
                contentRect: CGRect(x: frame.minX, y: screen.frame.maxY - frame.maxY, width: frame.width, height: frame.height).insetBy(dx: -8, dy: -8),
                styleMask: [.nonactivatingPanel, .borderless], backing: .buffered, defer: false
            )
            if CommandLine.arguments.contains("--floating") {
                cover.level = .floating
                let label = NSTextField(labelWithString: "CUA · 后台输入验证")
                label.sizeToFit()
                label.setFrameOrigin(NSPoint(x: 20, y: 20))
                cover.contentView?.addSubview(label)
            }
            cover.hidesOnDeactivate = false
            cover.isOpaque = true
            cover.hasShadow = false
            cover.backgroundColor = .windowBackgroundColor
            cover.order(.above, relativeTo: id)
            panel = cover
        }
        let covered = windows.prefix(index).contains {
            ($0[kCGWindowNumber as String] as? Int) == panel?.windowNumber && rect($0)?.contains(frame) == true
        }
        state["frame"] = [frame.minX, frame.minY, frame.width, frame.height]
        if let coverIndex = windows.firstIndex(where: { ($0[kCGWindowNumber as String] as? Int) == panel?.windowNumber }),
           let coverRect = rect(windows[coverIndex]) {
            state["panel"] = [coverRect.minX, coverRect.minY, coverRect.width, coverRect.height]
            state["above"] = coverIndex < index
        }
        let active = workspace.frontmostApplication?.processIdentifier
        if !tracking && active != pid { front = active }
        // Some Chrome builds steal activation during profile creation,
        // despite OpenConfiguration.activates=false. End setup on the
        // original app only while the new fixture still owns activation
        // and the user has not acted since launch.
        if !tracking && active == pid && front == initialFront?.processIdentifier && !returnedSetupActivation {
            let since = Date().timeIntervalSince(start)
            let quiet = [CGEventType.keyDown, .leftMouseDown, .rightMouseDown, .scrollWheel].allSatisfy {
                CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: $0) >= since
            }
            if quiet && initialFront?.isTerminated == false {
                returnedSetupActivation = true
                initialFront?.activate(options: [])
            }
        }
        state["setupActivation"] = returnedSetupActivation
        state["browserActive"] = active == pid
        if !tracking && covered && active != pid && FileManager.default.fileExists(atPath: marker.path) {
            mouse = NSEvent.mouseLocation
            reference = focusedElement()
            initialActivity = activity()
            tracking = true
        }
        state["title"] = windows[index][kCGWindowName as String]
        state["ready"] = covered && active == front && active != pid
        state["covered"] = covered
        state["pid"] = pid
        if tracking {
            samples += 1
            if !covered { uncovered += 1 }
            if active != front { changes += 1 }
            if NSEvent.mouseLocation != mouse { cursorChanges += 1 }
            if let reference {
                if let live = focusedElement() {
                    if !CFEqual(reference, live) { focusChanges += 1 }
                } else { focusChanges += 1 }
            }
        }
    } else if tracking { uncovered += 1 }
    state["hidEvents"] = tracking ? activity() &- initialActivity : 0
    state["samples"] = samples
    state["foregroundChanges"] = changes
    state["focusObserved"] = reference != nil
    state["focusChanges"] = focusChanges
    state["cursorChanges"] = cursorChanges
    state["uncovered"] = uncovered
    try? JSONSerialization.data(withJSONObject: state).write(to: output.appendingPathComponent("state"), options: .atomic)
}
app.run()
