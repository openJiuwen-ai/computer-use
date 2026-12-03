// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import CoreGraphics
import Darwin

// Read-only observer. After binding the original window, CG and AX sampling run
// in separate processes so an unresponsive AX provider cannot stall CG sampling.
func emit(_ values: [String: Any]) {
    var record = values
    record["at"] = Date().timeIntervalSince1970
    let data = try! JSONSerialization.data(withJSONObject: record, options: [.sortedKeys])
    FileHandle.standardOutput.write(data + Data([10]))
}

func focused(_ app: AXUIElement, attribute: String) -> AXUIElement? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(app, attribute as CFString, &value) == .success,
        let value, CFGetTypeID(value) == AXUIElementGetTypeID()
    else { return nil }
    return (value as! AXUIElement)
}

func differs(_ first: AXUIElement?, _ second: AXUIElement?) -> Bool {
    guard let first, let second else { return false }
    return !CFEqual(first, second)
}

struct SampleCoverage {
    // The Python harness reads the same system clock when it checks sampling before a write.
    private let started = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)
    private var first: UInt64?
    private var last: UInt64?
    private var maxGap: UInt64 = 0

    mutating func record(_ number: Int) -> [String: Any] {
        let now = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)
        if first == nil { first = now }
        if let last { maxGap = max(maxGap, now - last) }
        last = now
        return ["event": "sample", "sample": number, "sampledAtNs": now]
    }

    func end(_ summary: [String: Any]) {
        var result = summary
        result["event"] = "end"
        if let first, let last {
            result["firstSampleGapMs"] = Double(first - started) / 1_000_000
            result["maxGapMs"] = Double(maxGap) / 1_000_000
            result["lastSampleGapMs"] = Double(clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW) - last) / 1_000_000
        }
        emit(result)
    }
}

func observeFocus(_ stop: String, pid: pid_t) {
    let app = AXUIElementCreateApplication(pid)
    AXUIElementSetMessagingTimeout(app, 0.10)
    var initialWindow: AXUIElement?
    var initialElement: AXUIElement?
    var samples = 0
    var known = 0
    var confirmedChanges = 0
    var previousState: String?
    var coverage = SampleCoverage()
    while !FileManager.default.fileExists(atPath: stop) {
        autoreleasepool {
            let window = focused(app, attribute: kAXFocusedWindowAttribute)
            let element = focused(app, attribute: kAXFocusedUIElementAttribute)
            samples += 1
            if window != nil, element != nil { known += 1 }
            if samples == 1 {
                initialWindow = window
                initialElement = element
                emit(["event": "start", "pid": pid, "known": known == 1])
            }
            let changed = differs(window, initialWindow) || differs(element, initialElement)
            if changed { confirmedChanges += 1 }
            let comparisonComplete = initialWindow != nil && initialElement != nil && window != nil && element != nil
            let state = changed ? "changed" : comparisonComplete ? "stable" : "unknown"
            var sample = coverage.record(samples)
            if state != previousState {
                sample["event"] = "focus"
                sample["state"] = state
                previousState = state
            }
            emit(sample)
        }
        Thread.sleep(forTimeInterval: 0.08)
    }
    coverage.end(["samples": samples, "known": known, "confirmedChangedSamples": confirmedChanges])
}

struct Window {
    let id: Int
    let owner: pid_t
    let frame: CGRect

    var bounds: [CGFloat] { [frame.minX, frame.minY, frame.width, frame.height] }

    init?(_ values: [String: Any]) {
        guard values[kCGWindowLayer as String] as? Int == 0,
            let id = values[kCGWindowNumber as String] as? Int,
            let owner = values[kCGWindowOwnerPID as String] as? pid_t,
            let bounds = values[kCGWindowBounds as String] as? NSDictionary,
            let frame = CGRect(dictionaryRepresentation: bounds as CFDictionary)
        else { return nil }
        self.id = id
        self.owner = owner
        self.frame = frame
    }

    static func observedRows() -> [[String: Any]]? {
        CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], 0) as? [[String: Any]]
    }

    static func rows() -> [[String: Any]] {
        observedRows() ?? []
    }

    static func current() -> [Window] {
        rows().compactMap(Window.init)
    }

    static func visible(in rows: [[String: Any]]) -> [Window] {
        rows.compactMap { row in
            guard (row[kCGWindowAlpha as String] as? Double ?? 1) > 0,
                  let window = Window(row), !window.frame.isEmpty else { return nil }
            return window
        }
    }
}

// The optional native ID joins the AX focus to the same owner's on-screen CG row.
// The observer can still report CG order when this mapping is unavailable.
func focusedWindowID(for pid: pid_t) -> Int? {
    typealias GetWindow = @convention(c) (AXUIElement, UnsafeMutablePointer<CGWindowID>) -> Int32
    let app = AXUIElementCreateApplication(pid)
    AXUIElementSetMessagingTimeout(app, 0.10)
    guard let focus = focused(app, attribute: kAXFocusedWindowAttribute) else { return nil }
    var owner: pid_t = 0
    guard AXUIElementGetPid(focus, &owner) == .success, owner == pid,
          let library = dlopen(
            "/System/Library/Frameworks/ApplicationServices.framework/Frameworks/HIServices.framework/HIServices",
            RTLD_LAZY | RTLD_LOCAL) else { return nil }
    defer { dlclose(library) }
    guard let symbol = dlsym(library, "_AXUIElementGetWindow") else { return nil }
    AXUIElementSetMessagingTimeout(focus, 0.10)
    var id: CGWindowID = 0
    let status = unsafeBitCast(symbol, to: GetWindow.self)(focus, &id)
    return status == AXError.success.rawValue && id > 0 ? Int(id) : nil
}

struct ForegroundWindowGuard {
    let window: Window
    let source: String

    init?(windows: [Window], pid: pid_t, focusedWindowID: Int?) {
        let owned = windows.filter { $0.owner == pid }
        if let focusedWindowID, let focused = owned.first(where: { $0.id == focusedWindowID }) {
            window = focused
            source = "AXFocusedWindow"
        } else if let front = owned.first {
            window = front
            source = "CGWindowList"
        } else {
            return nil
        }
    }

    func state(in windows: [Window], targets: Set<pid_t>) -> [String: Any] {
        let original = windows.firstIndex { $0.id == window.id && $0.owner == window.owner }
        let overlapping = original.map { index in
            windows.filter { targets.contains($0.owner) && $0.frame.intersects(windows[index].frame) }
        } ?? []
        let above = original.map { index in
            windows[..<index].filter { $0.frame.intersects(windows[index].frame) }
        } ?? []
        return [
            "guardPresent": original != nil,
            "guardFrame": original.map { windows[$0].bounds as Any } ?? NSNull(),
            "overlapAbove": above.filter { targets.contains($0.owner) }.map(\.id),
            "sameOwnerOverlapAbove": above.filter { $0.owner == window.owner }.map(\.id),
            "overlappingTargetPids": Set(overlapping.map(\.owner)).sorted(),
            "overlappingTargetWindowIDs": overlapping.map(\.id).sorted(),
            "overlappingTargetFrames": Dictionary(uniqueKeysWithValues: overlapping.map { (String($0.id), $0.bounds) }),
        ]
    }
}

let permissionPanelHosts: Set<String> = [
    "com.apple.usernotificationcenter", "com.apple.securityagent",
    "com.apple.coreservicesuiagent", "com.apple.security.keychain-circle-notification",
]

func isPermissionPanelHost(_ bundleID: String?) -> Bool {
    bundleID.map { permissionPanelHosts.contains($0.lowercased()) } ?? false
}

func permissionPanelWindows(
    in rows: [[String: Any]],
    bundleID: (pid_t) -> String? = { NSRunningApplication(processIdentifier: $0)?.bundleIdentifier }
) -> [Int] {
    var hosts: [pid_t: Bool] = [:]
    return rows.compactMap { row -> Int? in
        guard let owner = row[kCGWindowOwnerPID as String] as? pid_t,
              let bounds = row[kCGWindowBounds as String] as? NSDictionary,
              let frame = CGRect(dictionaryRepresentation: bounds as CFDictionary),
              frame.width >= 100, frame.height >= 45,
              (row[kCGWindowAlpha as String] as? Double ?? 1) > 0.01
        else { return nil }
        let isHost = hosts[owner] ?? isPermissionPanelHost(bundleID(owner))
        hosts[owner] = isHost
        return isHost ? row[kCGWindowNumber as String] as? Int : nil
    }.sorted()
}

func visiblePermissionPanel(_ front: NSRunningApplication, _ rows: [[String: Any]]) -> [String: Any]? {
    let windows = permissionPanelWindows(in: rows)
    guard isPermissionPanelHost(front.bundleIdentifier) || !windows.isEmpty else { return nil }
    return ["event": "error", "reason": "preexisting_system_window",
            "detail": "A system permission host is already visible",
            "pid": front.processIdentifier, "systemWindowIDs": windows]
}

func pickerAdmission() {
    guard let front = NSWorkspace.shared.frontmostApplication, front.processIdentifier > 0,
          let rows = Window.observedRows()
    else {
        emit(["event": "error", "reason": "desktop_unknown",
              "detail": "The desktop permission state could not be observed before picker setup"])
        return
    }
    let state = visiblePermissionPanel(front, rows)
        ?? ["event": "clear", "pid": front.processIdentifier, "systemWindowIDs": []]
    emit(state.merging(["sampledAtNs": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)]) { original, _ in original })
}

func observeWindows(_ stop: String, bundles: [String]) {
    let workspace = NSWorkspace.shared
    let applications = bundles.map { NSRunningApplication.runningApplications(withBundleIdentifier: $0) }
    guard applications.allSatisfy({ $0.count == 1 }) else {
        emit(["event": "error", "reason": "target_processes_unavailable",
              "detail": "Need one running instance of each target application"])
        return
    }
    guard let front = workspace.frontmostApplication else {
        emit(["event": "error", "reason": "foreground_process_unknown", "detail": "No foreground process was identified"])
        return
    }
    let focusedID = focusedWindowID(for: front.processIdentifier)
    let initialRows = Window.rows()
    if let panel = visiblePermissionPanel(front, initialRows) {
        emit(panel)
        return
    }
    guard let original = ForegroundWindowGuard(
        windows: Window.visible(in: initialRows), pid: front.processIdentifier, focusedWindowID: focusedID
    ) else {
        emit(["event": "error", "reason": "foreground_has_no_regular_window",
              "detail": "The foreground process has no visible regular window",
              "pid": front.processIdentifier, "application": front.bundleIdentifier as Any? ?? NSNull()])
        return
    }
    let targets = Set(applications.flatMap { $0.map(\.processIdentifier) })
    guard !targets.contains(front.processIdentifier) else {
        emit(["event": "error", "detail": "The original foreground window must belong to another app"])
        return
    }
    let notice = workspace.notificationCenter.addObserver(
        forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
    ) { notification in
        if let application = notification.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication {
            emit(["event": "activation", "pid": application.processIdentifier])
        }
    }
    defer { workspace.notificationCenter.removeObserver(notice) }
    let initialCursor = NSEvent.mouseLocation
    let initialClipboard = NSPasteboard.general.changeCount
    var coverage = SampleCoverage()
    emit(["event": "start", "pid": front.processIdentifier, "window": original.window.id,
          "guardWindowSource": original.source, "axFocusedWindowID": focusedID as Any? ?? NSNull(),
          "clipboard": initialClipboard])
    var sample = 0
    var previous = Data()
    var moved = 0
    while !FileManager.default.fileExists(atPath: stop) {
        autoreleasepool {
            sample += 1
            let rows = Window.rows()
            var state = original.state(in: Window.visible(in: rows), targets: targets)
            if NSEvent.mouseLocation != initialCursor { moved += 1 }
            state["pid"] = workspace.frontmostApplication?.processIdentifier ?? -1
            state["systemWindowIDs"] = permissionPanelWindows(in: rows)
            state["clipboard"] = NSPasteboard.general.changeCount
            let signature = try! JSONSerialization.data(withJSONObject: state, options: [.sortedKeys])
            var record = coverage.record(sample)
            if signature != previous {
                record["event"] = "state"
                record["state"] = state
                previous = signature
            }
            emit(record)
        }
        RunLoop.current.run(until: Date().addingTimeInterval(0.025))
    }
    coverage.end(["samples": sample, "cursorMovedSamples": moved])
}

func windowIdentity(_ id: Int, bundle: String, requireUniqueFrame: Bool) {
    let apps = NSRunningApplication.runningApplications(withBundleIdentifier: bundle)
    let windows = Window.current()
    guard apps.count == 1, let app = apps.first, let launched = app.launchDate,
          let name = app.localizedName, NSWorkspace.shared.runningApplications.filter({ $0.localizedName == name }).count == 1,
          let window = windows.first(where: { $0.id == id && $0.owner == app.processIdentifier }),
          !requireUniqueFrame || windows.filter({ $0.owner == window.owner && $0.frame == window.frame }).count == 1
    else {
        emit(["event": "error", "detail": "The window ID does not identify one running instance and frame of the requested application"])
        exit(2)
    }
    let frame = window.frame
    emit(["event": "identity", "pid": window.owner, "bundle": bundle, "name": name, "window": id,
          "launched": launched.timeIntervalSince1970,
          "frame": [frame.minX, frame.minY, frame.width, frame.height]])
}

#if !DESKTOP_OBSERVER_TEST
let args = CommandLine.arguments
if args.count == 2, args[1] == "picker-admission" {
    pickerAdmission()
    exit(0)
}
guard args.count >= 3 else {
    emit(["event": "error", "detail": "usage: observer picker-admission | windows STOP [BUNDLE...] | focus STOP PID | window-identity|window-frame WID BUNDLE"])
    exit(2)
}
if args[1] == "windows" {
    let bundles = args.count == 3 ? ["com.apple.Maps", "md.obsidian"] : Array(args.dropFirst(3))
    observeWindows(args[2], bundles: bundles)
} else if args.count == 4, args[1] == "focus", let pid = pid_t(args[3]) {
    observeFocus(args[2], pid: pid)
} else if args.count == 4, ["window-identity", "window-frame"].contains(args[1]), let id = Int(args[2]), id > 0 {
    windowIdentity(id, bundle: args[3], requireUniqueFrame: args[1] == "window-identity")
} else {
    emit(["event": "error", "detail": "invalid observer mode"])
    exit(2)
}
#endif
