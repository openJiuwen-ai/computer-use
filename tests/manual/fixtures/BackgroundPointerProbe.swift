// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import CoreGraphics
import WebKit

func displayOf(_ window: NSWindow) -> [String: CGFloat]? {
    guard let display = window.screen?.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber
    else { return nil }
    return ["id": CGFloat(display.uint32Value), "backingScale": window.backingScaleFactor]
}

// The local canvas routes a completed drag through the live NSView hierarchy.
// Each zone owns its count, independently of SDK/AX observations.
final class DropZone: NSView {
    var drops = 0
    init(frame: CGRect, label: String) {
        super.init(frame: frame)
        setAccessibilityElement(true)
        setAccessibilityRole(.handle)
        setAccessibilityLabel(label)
    }
    required init?(coder: NSCoder) { fatalError() }
}

// Each window owns its own model. Only actual AppKit callbacks mutate it.
final class ProbeView: NSView {
    var clicks = 0, wheels = 0, offset: CGFloat = 0, commits = 0
    var box = CGRect(x: 100, y: 22, width: 42, height: 32)
    var down: CGPoint?, startBox: CGRect?, clicked = false
    let clickBox = CGRect(x: 8, y: 14, width: 58, height: 70)
    var events = [String]()
    private let drop = CGRect(x: 147, y: 55, width: 14, height: 12)
    private var exposesDragTargets = false
    private let gripElement = NSAccessibilityElement()
    private let dropElement = NSAccessibilityElement()
    private var zones = [DropZone]()
    private var zoneHits = [[String: Any]]()
    private var pointerPoints: [String: [CGFloat]] = [:]
    private var pointerDisplays: [String: [String: CGFloat]] = [:]
    var stepper: ProbeStepper?

    func exposeDragTargets() {
        exposesDragTargets = true
        for (element, label) in [(gripElement, "Probe drag source"), (dropElement, "Probe drag destination")] {
            element.setAccessibilityRole(.handle)
            element.setAccessibilityLabel(label)
            element.setAccessibilityParent(self)
            element.setAccessibilityWindow(window)
            element.setAccessibilityTopLevelUIElement(window)
        }
        setAccessibilityElement(false)
        setAccessibilityChildren([gripElement, dropElement])
        if CommandLine.arguments.contains("--partial-drop-cover") || CommandLine.arguments.contains("--full-drop-cover") {
            let group = NSView(frame: NSRect(x: 154, y: 62, width: 90, height: 44))
            group.setAccessibilityElement(true)
            group.setAccessibilityRole(.group)
            group.setAccessibilityLabel("Drop zones")
            addSubview(group)
            let target = DropZone(frame: group.bounds, label: "Probe drag destination")
            let cover = CommandLine.arguments.contains("--full-drop-cover") ? group.bounds : group.bounds.insetBy(dx: 20, dy: 0)
            let sibling = DropZone(frame: cover, label: "Competing drop zone")
            group.addSubview(target)
            group.addSubview(sibling)
            zones = [target, sibling]
            group.setAccessibilityChildren(zones)
            setAccessibilityChildren([gripElement, group])
        }
        updateDragFrames()
    }

    private func updateDragFrames() {
        guard exposesDragTargets, let window else { return }
        gripElement.setAccessibilityFrame(window.convertToScreen(convert(box, to: nil)))
        dropElement.setAccessibilityFrame(window.convertToScreen(convert(drop, to: nil)))
    }

    override func accessibilityHitTest(_ point: NSPoint) -> Any? {
        stepper?.read("viewHit")
        if exposesDragTargets {
            updateDragFrames()
            if gripElement.accessibilityFrame().contains(point) { return gripElement }
            if !zones.isEmpty, let window {
                let local = convert(window.convertPoint(fromScreen: point), from: nil)
                if let zone = hitTest(local) as? DropZone {
                    if zoneHits.count < 64 {
                        zoneHits.append(["zone": zone === zones[0] ? "target" : "competitor", "point": [local.x, local.y]])
                    }
                    return zone
                }
                return super.accessibilityHitTest(point)
            }
            if dropElement.accessibilityFrame().contains(point) { return dropElement }
        }
        return super.accessibilityHitTest(point)
    }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func draw(_ dirtyRect: NSRect) {
        NSColor.white.setFill(); bounds.fill()
        NSColor.systemBlue.setFill(); clickBox.fill()
        NSColor.systemOrange.setFill(); box.fill()
    }
    override func mouseDown(with event: NSEvent) {
        events.append("down")
        let p = convert(event.locationInWindow, from: nil)
        recordPointer("down", p)
        clicked = clickBox.contains(p)
        if box.contains(p) { down = p; startBox = box }
    }
    override func mouseDragged(with event: NSEvent) {
        events.append("dragged")
        if let down, let startBox {
            let p = convert(event.locationInWindow, from: nil)
            box = startBox.offsetBy(dx: p.x - down.x, dy: p.y - down.y)
            updateDragFrames()
            needsDisplay = true
        }
    }
    override func mouseUp(with event: NSEvent) {
        events.append("up")
        let p = convert(event.locationInWindow, from: nil)
        recordPointer("up", p)
        if clicked && clickBox.contains(p) { clicks += 1 }
        if down != nil {
            commits += 1
            if !zones.isEmpty, let zone = hitTest(p) as? DropZone { zone.drops += 1 }
        }
        clicked = false; down = nil; startBox = nil
    }
    override func scrollWheel(with event: NSEvent) {
        events.append("wheel")
        wheels += 1; offset += event.scrollingDeltaY
    }
    private func recordPointer(_ phase: String, _ point: CGPoint) {
        pointerPoints[phase] = [point.x, point.y]
        if trackCrossDisplay, let window { pointerDisplays[phase] = displayOf(window) }
    }
    var model: [String: Any] {
        var result: [String: Any] = ["clicks": clicks, "wheels": wheels, "offset": offset, "commits": commits,
            "rectangle": [box.minX, box.minY, box.width, box.height], "events": events, "pointerPoints": pointerPoints]
        if trackCrossDisplay { result["pointerDisplays"] = pointerDisplays }
        if !zones.isEmpty {
            result["drops"] = ["target": zones[0].drops, "competitor": zones[1].drops]
            result["zoneHits"] = zoneHits
        }
        return result
    }
}

// Keep the control's default first-mouse policy, autorepeat and AppKit tracking loop.
final class ProbeStepper: NSStepper {
    private var awaitingRelease = false
    private var delayedReads = 0
    private var reads: [String: Int] = [:]
    private var actionsSeen: [Int] = []
    private var eventsSeen: [[String: Any]] = []

    func attach(to view: ProbeView) {
        sizeToFit()
        setFrameOrigin(NSPoint(x: 200, y: 64))
        target = self
        action = #selector(stepped)
        view.stepper = self
        view.addSubview(self)
    }

    @objc private func stepped() { actionsSeen.append(integerValue) }

    func read(_ attribute: String) {
        reads[attribute, default: 0] += 1
        guard awaitingRelease, delayedReads == 0 else { return }
        delayedReads += 1
        Thread.sleep(forTimeInterval: 0.65)
    }

    func note(_ phase: String, _ event: NSEvent?) {
        var row: [String: Any] = ["phase": phase, "ns": clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)]
        if let event {
            row["type"] = event.type.rawValue
            if event.type == .leftMouseDown || event.type == .leftMouseUp { row["number"] = event.eventNumber }
            if event.type == .leftMouseUp { awaitingRelease = false }
        }
        eventsSeen.append(row)
    }

    override func mouseDown(with event: NSEvent) {
        note("down", event)
        awaitingRelease = true
        super.mouseDown(with: event)
        note("trackingReturned", NSApp.currentEvent)
    }

    var sample: [String: Any] {
        let rect = convert(bounds, to: nil)
        return ["actions": actionsSeen, "value": integerValue, "autorepeat": autorepeat,
                "reads": reads, "delayedReads": delayedReads, "events": eventsSeen,
                "point": [rect.midX, rect.minY + 0.72 * rect.height]]
    }
}

func coveredPlacement(
    for pid: pid_t, contentRect: CGRect, sideBySide: Bool = false
) -> (window: CGWindowID, frame: CGRect)? {
    guard let primary = NSScreen.screens.first,
        let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], 0) as? [[String: Any]],
        let front = rows.first(where: { row in
            (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == pid
                && (row[kCGWindowLayer as String] as? NSNumber)?.intValue == 0
                && ((row[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 1) > 0
        }), let number = front[kCGWindowNumber as String] as? NSNumber,
        let bounds = front[kCGWindowBounds as String] as? NSDictionary,
        let guardFrame = CGRect(dictionaryRepresentation: bounds as CFDictionary)
    else { return nil }
    let desktopTop = primary.frame.maxY
    let cover = CGRect(x: guardFrame.minX, y: desktopTop - guardFrame.maxY,
                       width: guardFrame.width, height: guardFrame.height)
    let windowSize = NSWindow.frameRect(forContentRect: contentRect, styleMask: [.titled]).size
    for screen in NSScreen.screens {
        let available = screen.visibleFrame.intersection(cover).insetBy(dx: 12, dy: 12)
        let totalWidth = sideBySide ? 2 * windowSize.width + 8 : windowSize.width
        if available.width >= totalWidth, available.height >= windowSize.height {
            let frame = CGRect(x: (available.midX - totalWidth / 2).rounded(.down),
                               y: (available.midY - windowSize.height / 2).rounded(.down),
                               width: windowSize.width, height: windowSize.height)
            if available.contains(frame) { return (number.uint32Value, frame) }
        }
    }
    return nil
}

// Record a business click only after the embedded document reports a trusted
// event on its own button. Each overlapping window has a separate handler.
final class WebButtonProbe: NSObject, WKScriptMessageHandler {
    var ready = false
    var events = [String]()
    var documentEvents = [[String: Any]]()
    var edits = 0

    func attach(to view: NSView) {
        let configuration = WKWebViewConfiguration()
        configuration.userContentController.add(self, name: "buttonProbe")
        let web = WKWebView(frame: view.bounds, configuration: configuration)
        web.autoresizingMask = [.width, .height]
        view.addSubview(web)
        web.loadHTMLString("""
            <style>button {position:absolute; left:8px; bottom:14px; width:58px; height:70px;
              appearance:none; border:0; border-radius:0; background:#007aff}</style>
            <button aria-label="Test button"></button>
            <script>
            const button = document.querySelector('button')
            \(testWithdrawal ? """
            button.addEventListener('click', () => {
              button.value = String(Number(button.value) + 1)
              window.webkit.messageHandlers.buttonProbe.postMessage({edits: Number(button.value)})
            })
            """ : "")
            for (const type of ['mousedown', 'mouseup', 'click']) {
              document.addEventListener(type, event => {
                window.webkit.messageHandlers.buttonProbe.postMessage({
                  type, onButton: event.target === button, trusted: event.isTrusted, x: event.clientX, y: event.clientY
                })
              }, true)
              button.addEventListener(type, event => {
                if (event.isTrusted) window.webkit.messageHandlers.buttonProbe.postMessage(type)
              })
            }
            window.webkit.messageHandlers.buttonProbe.postMessage('ready')
            </script>
            """, baseURL: nil)
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame else { return }
        if let revision = message.body as? [String: Int], let value = revision["edits"] { edits = value; return }
        if let sample = message.body as? [String: Any] { documentEvents.append(sample); return }
        guard let event = message.body as? String else { return }
        if event == "ready" { ready = true }
        else { events.append(event) }
    }
}

func commandContext() -> [String: String] {
    ["key": hosts.first { $0.value.isKeyWindow }?.key ?? "",
     "main": hosts.first { $0.value.isMainWindow }?.key ?? ""]
}

final class DocumentCommandButton: NSButton {
    var downs = [[String: String]]()
    override func mouseDown(with event: NSEvent) {
        downs.append(commandContext())
        super.mouseDown(with: event)
    }
}

final class PointerProbeWindow: NSWindow {
    var mouseEvents = [[String: Any]]()
    var commands = [[String: String]](), commandButtons = [String: DocumentCommandButton]()
    func addDocumentCommands() {
        guard let contentView else { return }
        for (index, kind) in ["responder", "explicit"].enumerated() {
            let button = DocumentCommandButton(title: kind, target: kind == "explicit" ? self : nil,
                                               action: #selector(recordDocumentCommand(_:)))
            button.frame = NSRect(x: 10 + 125 * index, y: 94, width: 116, height: 30)
            contentView.addSubview(button)
            commandButtons[kind] = button
        }
    }
    @objc func recordDocumentCommand(_ sender: NSButton) {
        var record = commandContext()
        record["source"] = hosts.first { $0.value === sender.window }?.key ?? ""
        record["button"] = sender.title
        commands.append(record)
    }
    var commandState: [String: Any] {
        ["commands": commands, "downs": commandButtons.mapValues(\.downs), "points": commandButtons.mapValues {
            let center = $0.convert(NSPoint(x: $0.bounds.midX, y: $0.bounds.midY), to: nil)
            return [center.x, center.y]
        }]
    }
    override func isAccessibilityModal() -> Bool {
        (contentView as? ProbeView)?.stepper?.read("windowModal")
        return super.isAccessibilityModal()
    }
    override func accessibilityHitTest(_ point: NSPoint) -> Any? {
        (contentView as? ProbeView)?.stepper?.read("windowHit")
        return super.accessibilityHitTest(point)
    }
    override func sendEvent(_ event: NSEvent) {
        if event.type == .leftMouseUp { (contentView as? ProbeView)?.stepper?.note("windowUp", event) }
        if useWebButtons, event.type == .leftMouseDown || event.type == .leftMouseUp {
            let point = event.locationInWindow
            var sample: [String: Any] = ["type": event.type == .leftMouseDown ? "down" : "up",
                                         "x": point.x, "y": point.y, "key": isKeyWindow, "active": NSApp.isActive]
            if testWithdrawal { sample["ns"] = DispatchTime.now().uptimeNanoseconds; sample["visible"] = isVisible }
            mouseEvents.append(sample)
        }
        super.sendEvent(event)
        if testWithdrawal, self === hosts["target"], event.type == .leftMouseDown,
           let view = contentView as? ProbeView, view.clickBox.contains(view.convert(event.locationInWindow, from: nil)),
           consumeFlag("withdraw-on-down") { withdrawTarget("mouseDown") }
    }
}

let dir = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let session = CommandLine.arguments[2]
let app = NSApplication.shared
let front = NSWorkspace.shared.frontmostApplication?.processIdentifier
let screen = NSScreen.screens[0].visibleFrame
let content = CGRect(x: screen.minX + 50, y: screen.minY + 50, width: 282, height: 150)
let elementDrags = CommandLine.arguments.contains("--element-drags")
let checkOrder = CommandLine.arguments.contains("--covered-window")
let useWebButtons = CommandLine.arguments.contains("--web-buttons")
let useSteppers = CommandLine.arguments.contains("--stepper")
let useDocumentCommands = CommandLine.arguments.contains("--document-commands")
let testWithdrawal = CommandLine.arguments.contains("--withdraw-window")
let trackCrossDisplay = CommandLine.arguments.contains("--cross-display")
let sideBySide = CommandLine.arguments.contains("--side-by-side")
let placement: (window: CGWindowID, frame: CGRect)?
if elementDrags || checkOrder, let front {
    placement = coveredPlacement(for: front, contentRect: content, sideBySide: sideBySide)
} else {
    placement = nil
}
if (elementDrags || checkOrder) && placement == nil {
    FileHandle.standardError.write(Data("No covered placement in the current foreground window.\n".utf8))
    exit(2)
}
var hosts: [String: PointerProbeWindow] = [:], models: [String: ProbeView] = [:]
var webButtons = [String: WebButtonProbe]()
var orderSamples = 0, orderUnknown = 0, raised = false
var changedFront = false
let observer = NSWorkspace.shared.notificationCenter.addObserver(
    forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main
) { note in
    if let next = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication,
       next.processIdentifier != front { changedFront = true }
}
for name in ["target", "sibling"] {
    // The sibling physically overlaps the target; each event must stay in its addressed window.
    var style: NSWindow.StyleMask = CommandLine.arguments.contains("--title-controls") ? [.titled, .closable] : [.titled]
    if testWithdrawal { style.insert(.miniaturizable) }
    let w = PointerProbeWindow(contentRect: content, styleMask: style, backing: .buffered, defer: false)
    if let placement {
        let offset = sideBySide && name == "sibling" ? placement.frame.width + 8 : 0
        w.setFrame(placement.frame.offsetBy(dx: offset, dy: 0), display: false)
    }
    w.isReleasedWhenClosed = false
    if testWithdrawal { w.animationBehavior = .none }
    w.title = session + " " + name
    let view = ProbeView(frame: w.contentView!.bounds)
    w.contentView = view
    if useSteppers { ProbeStepper(frame: .zero).attach(to: view) }
    if elementDrags { view.exposeDragTargets() }
    if useWebButtons {
        let button = WebButtonProbe()
        button.attach(to: view)
        webButtons[name] = button
    }
    if useDocumentCommands { w.addDocumentCommands() }
    hosts[name] = w; models[name] = view
    w.orderBack(nil)
}
var withdrawals = [[String: Any]]()
var expectedWithdrawal: String?, reappeared = false
var measuredSamples = 0, measuredUnknown = 0, measuredRaise = false
if testWithdrawal {
    let center = NotificationCenter.default
    _ = center.addObserver(forName: NSApplication.didUnhideNotification, object: app, queue: .main) { _ in
        if expectedWithdrawal == "hidden" { reappeared = true }
    }
    _ = center.addObserver(forName: NSWindow.didDeminiaturizeNotification, object: hosts["target"], queue: .main) { _ in
        if expectedWithdrawal == "minimized" { reappeared = true }
    }
}
func withdrawTarget(_ stage: String) {
    let target = hosts["target"]!, sibling = hosts["sibling"]!
    let wasKey = target.isKeyWindow
    target.orderOut(nil)
    withdrawals.append(["stage": stage, "targetWasKey": wasKey, "siblingBecameKey": sibling.isKeyWindow,
                        "targetVisible": target.isVisible, "ns": DispatchTime.now().uptimeNanoseconds])
    expectedWithdrawal = "orderedOut"
}
func consumeFlag(_ name: String) -> Bool {
    let url = dir.appendingPathComponent(name)
    return (try? FileManager.default.removeItem(at: url)) != nil
}
Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { _ in
    let w = hosts["target"]!
    var state: [String: Any] = ["pid": ProcessInfo.processInfo.processIdentifier,
        "frontChanged": changedFront, "inFront": NSWorkspace.shared.frontmostApplication?.processIdentifier
            == ProcessInfo.processInfo.processIdentifier,
        "size": [w.frame.width, w.frame.height], "models": models.mapValues(\.model),
        "windows": hosts.mapValues(\.windowNumber)]
    if trackCrossDisplay { state["windowDisplays"] = hosts.compactMapValues(displayOf) }
    if let placement { state["placementGuardWID"] = placement.window }
    if testWithdrawal {
        switch expectedWithdrawal {
        case "orderedOut" where w.isVisible, "minimized" where !w.isMiniaturized, "hidden" where !app.isHidden:
            reappeared = true
        default: break
        }
        if consumeFlag("withdraw-before") { withdrawTarget("beforeClick") }
        if consumeFlag("minimize-target") {
            // Keep the sibling key during minimization. AppKit otherwise may
            // front its replacement during fixture setup on the user's desktop.
            hosts["sibling"]?.makeKey()
            w.miniaturize(nil)
            expectedWithdrawal = "minimized"
        }
        if consumeFlag("hide-app") { app.hide(nil); expectedWithdrawal = "hidden" }
        if consumeFlag("restore-target") {
            expectedWithdrawal = nil
            w.orderBack(nil)
            w.makeKey()
        }
        state["withdrawals"] = withdrawals
        state["reappeared"] = reappeared
        state["visible"] = hosts.mapValues(\.isVisible)
        state["keyWindows"] = hosts.mapValues(\.isKeyWindow)
        state["minimized"] = hosts.mapValues(\.isMiniaturized)
        state["hidden"] = app.isHidden
        state["edits"] = webButtons.mapValues(\.edits)
    }
    if useSteppers { state["steppers"] = models.compactMapValues { $0.stepper?.sample } }
    if useDocumentCommands {
        state["documentCommands"] = hosts.mapValues(\.commandState)
        state["documentContext"] = commandContext()
    }
    if useWebButtons {
        state["webReady"] = webButtons.values.allSatisfy(\.ready)
        state["webEvents"] = webButtons.mapValues(\.events)
        state["documentEvents"] = webButtons.mapValues(\.documentEvents)
        state["windowEvents"] = hosts.mapValues(\.mouseEvents)
        state["keyWindows"] = hosts.mapValues(\.isKeyWindow)
        state["applicationActive"] = app.isActive
    }
    if checkOrder, let placement {
        orderSamples += 1
        let rows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]] ?? []
        let fixturePID = ProcessInfo.processInfo.processIdentifier
        let guardIndex = rows.firstIndex {
            ($0[kCGWindowNumber as String] as? NSNumber)?.uint32Value == placement.window
                && ($0[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == front
        }
        let own = rows.indices.filter { index in
            let row = rows[index]
            return (row[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == fixturePID
                && (row[kCGWindowLayer as String] as? NSNumber)?.intValue == 0
        }
        let named = Set(own.compactMap { rows[$0][kCGWindowName as String] as? String })
        if testWithdrawal { state["onScreen"] = hosts.mapValues { named.contains($0.title) } }
        let expected = hosts.values.filter { !testWithdrawal || ($0.isVisible && !$0.isMiniaturized && !app.isHidden) }
        let orderKnown = guardIndex != nil && expected.allSatisfy { named.contains($0.title) }
        if let guardIndex {
            raised = raised || own.contains { $0 < guardIndex }
        }
        if !orderKnown { orderUnknown += 1 }
        if testWithdrawal {
            if let guardIndex {
                state["aboveGuard"] = own.filter { $0 < guardIndex }.map {
                    ["id": rows[$0][kCGWindowNumber as String] ?? -1, "title": rows[$0][kCGWindowName as String] ?? ""]
                }
            }
            if FileManager.default.fileExists(atPath: dir.appendingPathComponent("measure-input").path) {
                measuredSamples += 1
                if !orderKnown { measuredUnknown += 1 }
                if let guardIndex, own.contains(where: { $0 < guardIndex }) { measuredRaise = true }
            }
            state["inputOrder"] = ["samples": measuredSamples, "unknown": measuredUnknown, "raised": measuredRaise] as [String: Any]
        }
        state["order"] = ["samples": orderSamples, "unknown": orderUnknown, "raised": raised] as [String: Any]
    }
    let data = try! JSONSerialization.data(withJSONObject: state)
    try! data.write(to: dir.appendingPathComponent("state.json"), options: .atomic)
    if FileManager.default.fileExists(atPath: dir.appendingPathComponent("stop").path) { exit(0) }
}
app.run()
