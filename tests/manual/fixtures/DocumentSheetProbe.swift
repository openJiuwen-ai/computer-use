// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import AppKit

final class SheetProbeWindow: NSWindow {
    var pointerDown: (() -> Void)?
    override func sendEvent(_ event: NSEvent) {
        if event.type == .leftMouseDown { pointerDown?() }
        super.sendEvent(event)
    }
}

final class DocumentSheetProbe: NSObject, NSApplicationDelegate {
    let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
    var windows = [String: NSWindow]()
    var calls = [String]()
    var downs = [String]()
    var lastCommand = ""
    var crossedForeground = false
    var observedForegroundOrder = false
    var frontmostSeen = false
    var foregrounds = Set<pid_t>()
    var observer: NSObjectProtocol?
    let started = Date()

    func applicationDidFinishLaunching(_ notification: Notification) {
        for (index, name) in ["Host", "Neighbor", "First", "Second", "Critical"].enumerated() {
            let document = index < 2
            let window = SheetProbeWindow(contentRect: NSRect(x: 75 + 420 * (index % 2), y: 70,
                                                      width: document ? 400 : 270, height: document ? 250 : 135),
                                  styleMask: [.titled, .closable], backing: .buffered, defer: false)
            window.pointerDown = { [weak self] in self?.downs.append(name) }
            window.title = "Sheet Probe \(name)"
            window.isReleasedWhenClosed = false
            window.animationBehavior = .none
            window.level = NSWindow.Level(rawValue: NSWindow.Level.normal.rawValue - 1)
            let button = NSButton(title: "Run document command", target: self, action: #selector(clicked(_:)))
            button.frame = NSRect(x: 24, y: 36, width: 205, height: 32)
            window.contentView?.addSubview(button)
            let label = NSTextField(labelWithString: "\(name) controls")
            label.frame = NSRect(x: 25, y: 85, width: 210, height: 28)
            window.contentView?.addSubview(label)
            windows[name] = window
            if document { window.orderBack(nil) }
        }
        observer = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification,
                                                                      object: nil, queue: .main) { [weak self] _ in
            self?.sampleFront()
        }
        let timer = Timer(timeInterval: 0.05, repeats: true) { [weak self] _ in self?.poll() }
        RunLoop.main.add(timer, forMode: .common)
        poll()
    }

    @objc func clicked(_ sender: NSButton) {
        if let window = sender.window {
            calls.append(name(window))
            snapshot()
        }
    }

    func name(_ window: NSWindow?) -> String {
        windows.first { $0.value === window }?.key ?? ""
    }

    func sampleFront() {
        if let pid = NSWorkspace.shared.frontmostApplication?.processIdentifier {
            foregrounds.insert(pid)
            frontmostSeen = frontmostSeen || pid == ProcessInfo.processInfo.processIdentifier
        }
    }

    func poll() {
        if FileManager.default.fileExists(atPath: output.appendingPathComponent("stop").path) ||
            Date().timeIntervalSince(started) > 150 {
            NSApp.terminate(nil)
            return
        }
        let url = output.appendingPathComponent("command")
        if let command = try? String(contentsOf: url, encoding: .utf8),
           let host = windows["Host"], let window = windows[String(command.dropFirst())] {
            try? FileManager.default.removeItem(at: url)
            if command.hasPrefix("+") {
                if window === windows["Critical"] { host.beginCriticalSheet(window, completionHandler: nil) }
                else { host.beginSheet(window, completionHandler: nil) }
            } else { host.endSheet(window) }
            lastCommand = command
        }
        snapshot()
    }

    func snapshot() {
        sampleFront()
        guard let host = windows["Host"] else { return }
        let ownNumbers = Dictionary(uniqueKeysWithValues: windows.map { ($0.value.windowNumber, $0.key) })
        let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
        if let foreground = NSWorkspace.shared.frontmostApplication?.processIdentifier,
           let reference = list.firstIndex(where: {
               ($0[kCGWindowOwnerPID as String] as? Int32) == foreground && ($0[kCGWindowLayer as String] as? Int) == 0
           }), let firstOwned = list.firstIndex(where: { ($0[kCGWindowNumber as String] as? Int).flatMap { ownNumbers[$0] } != nil }) {
            observedForegroundOrder = true
            crossedForeground = crossedForeground || firstOwned < reference
        }
        let order = list.compactMap { ($0[kCGWindowNumber as String] as? Int).flatMap { ownNumbers[$0] } }
        let state: [String: Any] = ["pid": ProcessInfo.processInfo.processIdentifier, "calls": calls, "downs": downs,
                                    "last": lastCommand, "sheets": host.sheets.map { name($0) },
                                    "attached": name(host.attachedSheet), "key": name(NSApp.keyWindow),
                                    "visible": windows.filter { $0.value.isVisible }.keys.sorted(), "order": order,
                                    "numbers": windows.mapValues { $0.windowNumber }, "frontmostSeen": frontmostSeen,
                                    "foregrounds": foregrounds.sorted(), "crossedForeground": crossedForeground,
                                    "observedForegroundOrder": observedForegroundOrder]
        if let data = try? JSONSerialization.data(withJSONObject: state) {
            try? data.write(to: output.appendingPathComponent("state.json"), options: .atomic)
        }
    }
}
let app = NSApplication.shared
_ = app.setActivationPolicy(.accessory)
let probe = DocumentSheetProbe()
app.delegate = probe
app.run()
