// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import QuartzCore

/// Private, non-activating helper. No access to the driver's session or input providers.
@MainActor final class AgentPointerDisplay {
    private static var windowIDs = Set<CGWindowID>()

    static func run() {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        app.finishLaunching()
        app.setActivationPolicy(.accessory)
        let display = AgentPointerDisplay()
        DispatchQueue.global(qos: .userInitiated).async {
            let decoder = JSONDecoder()
            while let line = readLine() {
                guard let frame = try? decoder.decode(AgentPointerFrame.self, from: Data(line.utf8)) else { continue }
                DispatchQueue.main.sync { display.accept(frame) }
            }
            DispatchQueue.main.sync { display.stop() }
            exit(0)
        }
        app.run()
    }

    private struct Target: Sendable {
        let window: AgentPointerSurface?
        let point: CGPoint?
        var restingOffset: CGPoint? = nil
    }
    private struct Picture: Sendable {
        let frame: CGRect
        let point: CGPoint
        let level: Int
        let windowID: CGWindowID
        let pid: pid_t
    }
    private enum Resolution: Sendable { case resolved(Picture), unavailable, offscreen }
    private var role: String?
    private var physical = false
    private let handoff = AgentPointerHandoff.shared
    private let taskScoped = AgentPointer.taskScoped
    private var activeSince = 0.0
    private var lastNotice = 0.0
    private var gestureUntil = 0.0
    private var dropUntil = 0.0
    private var dropPending = false
    private var lastPoint: CGPoint?
    private let queue = DispatchQueue(label: "computer-use.pointer-geometry", qos: .utility)
    private var generation: UInt64 = 0
    private var revision: UInt64 = 0
    private var target: Target?
    private var observedWindow: AgentPointerSurface?
    // Window-local display positions only, never provider identities or input routes.
    private var anchors = [Target]()
    private var visualState = AgentPointerVisualState()
    private var active: Bool { visualState.active }
    private var busy = false
    private var pulsePending = 0
    private var dragging = false
    private var hold = AgentPointerHold()
    private var releasePending = false
    private var button = "left"
    private var direction: String?
    private var lastQuery: TimeInterval = 0
    private var lastPaint: TimeInterval = 0
    private var timer: Timer?
    private var panel: PointerPanel?
    private var appearance: AgentPointerAppearance?
    private var shownWindow: CGWindowID?
    private var shownPID: pid_t?

    private func clearFeedback() {
        direction = nil
        releasePending = false
        dropPending = false
        dropUntil = 0
        gestureUntil = 0
        pulsePending = 0
        appearance?.cancelFeedback()
    }

    func accept(_ frame: AgentPointerFrame) {
        let now = ProcessInfo.processInfo.systemUptime
        if frame.kind != .observe { lastNotice = now }
        switch frame.kind {
        case .task:
            physical = true
            handoff.input()
            startTimer()
            tick()
        case .stop:
            stop()
        case .observe:
            if let window = frame.window { observe(window) }
        case .begin:
            // A directed operation never moves the global pointer.
            if taskScoped && frame.global != true { return }
            generation = frame.generation
            visualState.begin()
            activeSince = now
            // A skipped terminal frame must not strand later independent gestures.
            if hold.owner != nil && frame.continuesHold == true { return }
            hold = AgentPointerHold()
            role = frame.role
            if !physical || frame.global != true {
                revision &+= 1
                target = nil
                hide()
            }
            physical = frame.global == true
            button = frame.button ?? "left"
            dragging = false
            clearFeedback()
            if physical, taskScoped || role != nil {
                set(Target(window: nil, point: AgentPointerCursor.mouseLocation), generation: generation, pulses: 0)
            }
        case .aim, .move:
            guard generation == frame.generation, hold.owner == nil else { return }
            if let value = frame.role { role = value }
            if let point = frame.point {
                set(Target(window: frame.window, point: point), generation: generation, pulses: frame.pulses ?? 0,
                    dragging: frame.dragging, direction: frame.direction)
            } else if let window = frame.window,
                let anchor = anchors.last(where: { $0.window?.id == window.id && $0.window?.pid == window.pid })
            {
                set(anchor, generation: generation, pulses: 0)
            }
        case .down, .held:
            guard let point = frame.point else { return }
            if frame.kind == .down && frame.generation == generation {
                hold.begin(frame.generation, at: point, now: now)
            }
            guard hold.owner == frame.generation else { return }
            physical = frame.window == nil
            hold.move(frame.generation, to: point)
            set(Target(window: frame.window, point: point), generation: frame.generation, pulses: 0, held: true)
        case .ended:
            guard let point = frame.point, hold.owner == frame.generation else { return }
            guard frame.success != false else { stop(); return }
            dropPending = hold.state(at: now) == .dragging
            _ = hold.end(frame.generation)
            if !active { visualState.finish(at: now) }
            releasePending = true
            set(Target(window: frame.window, point: point), generation: frame.generation, pulses: 0,
                dragging: false, held: true)
        case .finish:
            finish(generation: frame.generation, success: frame.success == true)
        }
    }

    /// Observations alone never place a cursor at a guessed window centre.
    func observe(_ window: AgentPointerSurface) {
        guard target != nil, !visualState.expired else { return }
        observedWindow = window
    }

    private func rememberAnchor(_ target: Target) {
        guard let window = target.window, target.restingOffset != nil else { return }
        anchors.removeAll { $0.window?.id == window.id && $0.window?.pid == window.pid }
        anchors.append(target)
        if anchors.count > 32 { anchors.removeFirst() }
    }

    private func recoverObservedWindow() {
        guard let previous = target?.window else { return }
        guard !active, let window = observedWindow, window.id != previous.id || window.pid != previous.pid else {
            return
        }
        let offset =
            anchors.last { $0.window?.id == window.id && $0.window?.pid == window.pid }?.restingOffset
            ?? CGPoint(x: window.frame.width / 2, y: window.frame.height / 2)
        target = Target(window: window, point: nil, restingOffset: offset)
        observedWindow = nil
        revision &+= 1
        clearFeedback()
    }

    private func set(
        _ target: Target, generation: UInt64, pulses: Int, dragging: Bool? = nil, direction: String? = nil,
        held: Bool = false
    ) {
        guard held || (self.generation == generation && active) else { return }
        if !taskScoped && (self.target?.window?.id != target.window?.id || self.target?.window?.pid != target.window?.pid) {
            panel?.orderOut(nil)
            appearance?.cancelFeedback()
        }
        if physical { handoff.input() } else { handoff.stop() }
        var anchored = target
        if let point = target.point, let window = target.window {
            // Coordinates are already known at dispatch. Capture their local
            // offset now, without waiting for a display callback.
            anchored.restingOffset = CGPoint(x: point.x - window.frame.minX, y: point.y - window.frame.minY)
        }
        self.target = anchored
        observedWindow = nil
        revision &+= 1
        pulsePending = max(pulsePending, pulses)
        if let direction { self.direction = direction }
        rememberAnchor(anchored)
        if let dragging {
            if self.dragging && !dragging {
                releasePending = true
                dropPending = true
            }
            self.dragging = dragging
            updateAppearance()
        }
        startTimer()
        tick()
    }

    private func startTimer() {
        if timer == nil {
            let timer = Timer(timeInterval: 0.08, repeats: true) { [weak self] _ in
                MainActor.assumeIsolated { self?.tick() }
            }
            RunLoop.main.add(timer, forMode: .common)
            self.timer = timer
        }
    }

    private func finish(generation: UInt64, success: Bool) {
        guard generation == self.generation else { return }
        visualState.finish(at: ProcessInfo.processInfo.systemUptime)
        dragging = false
        updateAppearance()
        if taskScoped {
            role = nil
            if !success { clearFeedback() }
            return
        }
        // Failure cancels feedback, not the attempted position. Do not move
        // back to an older control or discard unresolved geometry.
        if !success { hide(); role = nil; clearFeedback() }
        if target == nil { hide() }
    }

    func stop() {
        clearDecoration()
        visualState = AgentPointerVisualState()
    }

    private func clearDecoration() {
        generation &+= 1
        revision &+= 1
        target = nil
        lastPoint = nil
        role = nil
        observedWindow = nil
        anchors.removeAll()
        clearFeedback()
        hold = AgentPointerHold()
        dragging = false
        // Retiring the panel must not leave an AppKit order-out animation
        // running after the driver exits.
        panel?.animationBehavior = .none
        hide()
        appearance?.stop()
        if let panel {
            Self.windowIDs.remove(CGWindowID(panel.windowNumber))
            panel.close()
        }
        panel = nil
        appearance = nil
        shownWindow = nil
        shownPID = nil
    }

    private func hide() {
        handoff.stop()
        panel?.orderOut(nil)
        appearance?.hide()
        timer?.invalidate()
        timer = nil
    }

    private func updateAppearance() {
        appearance?.setReducedMotion(NSWorkspace.shared.accessibilityDisplayShouldReduceMotion)
        let now = ProcessInfo.processInfo.systemUptime
        let idle = visualState.opacity(at: now) < 1
        let state = hold.state(at: now) ?? (dragging ? .dragging : idle ? .idle : .active)
        appearance?.setState(state)
        let system = physical ? lastPoint.flatMap { AgentPointerCursor.role(at: $0) } : nil
        let glyph = AgentPointerCursor.resolve(
            state: state, role: role, system: system, activeFor: active ? now - activeSince : 0,
            gesture: now < gestureUntil || pulsePending > 0 || direction != nil, drop: now < dropUntil)
        appearance?.showPointer(physical, role: glyph)
    }

    private func tick() {
        let now = ProcessInfo.processInfo.systemUptime
        if taskScoped && physical {
            // A desktop cursor belongs to the screen, never to a dismissed
            // menu or the window that was under it at the previous click.
            // The renderer exits on driver EOF, even if the task was cancelled.
            guard handoff.update(at: now, holding: hold.owner != nil || active) else { return }
            let point = AgentPointerCursor.mouseLocation
            let frame = CGRect(origin: point, size: CGSize(width: 1, height: 1))
            draw(Picture(frame: frame, point: point, level: 0, windowID: 0, pid: 0))
            return
        }
        // A dropped end can never pin a decoration forever, even after a lost last gesture.
        if (active || hold.owner != nil) && now - lastNotice >= 65 {
            stop()
            return
        }
        if hold.owner == nil && visualState.expireIfIdle(at: now) {
            // Close the panel, stop animation/timers and release target handles.
            // Keep the expired state until a new operation begins; reads alone
            // must not resurrect the decoration. Revision rejects late results.
            clearDecoration()
            return
        }
        guard target != nil else {
            hide()
            return
        }
        // Idle opacity is independent of geometry latency, capture/occlusion and
        // window motion. None of those count as a new agent operation.
        updateAppearance()
        // A hung geometry provider must not freeze a stale overlay over the
        // user's next window. Also coalesce dense drag events to <= 12.5 Hz;
        // Core Animation renders movement independently at display refresh.
        if physical {
            guard handoff.update(at: now, holding: hold.owner != nil || active) else { return }
        } else if !active && hold.owner == nil && now - lastNotice > 0.85 {
            hide()
            return
        }
        if busy, now - lastPaint > 0.3 {
            handoff.restore()
            panel?.orderOut(nil)
        }
        guard now - lastQuery >= 0.08 else { return }
        guard !busy, let target else { return }
        busy = true
        lastQuery = now
        let revision = revision, ownWindows = Self.windowIDs, decoration = NativeDesktopDecoration.windowTitle
        queue.async { [weak self] in
            let picture = Self.picture(target, excluding: ownWindows, decoration: decoration)
            DispatchQueue.main.async { [weak self] in
                guard let self else { return }
                self.busy = false
                guard self.revision == revision, self.target != nil else { return }
                if case .resolved(let picture) = picture {
                    let window = AgentPointerSurface(id: picture.windowID, pid: picture.pid, frame: picture.frame)
                    // Commit geometry even when occluded. Visibility is not
                    // evidence that a target resolved, failed or changed.
                    self.target = Target(
                        window: window, point: nil,
                        restingOffset: CGPoint(
                            x: picture.point.x - picture.frame.minX, y: picture.point.y - picture.frame.minY))
                    if let target = self.target { self.rememberAnchor(target) }
                    // Resolve an element once; caret/editor/layout updates must
                    // not keep dragging the cursor around during the operation.
                    if picture.frame.contains(picture.point) {
                        self.draw(picture)
                    } else {
                        self.handoff.stop()
                        self.panel?.orderOut(nil)
                        self.clearFeedback()
                    }
                } else {
                    self.handoff.stop()
                    self.panel?.orderOut(nil)
                    // Keep the latest intent, never fall back to an older
                    // control just because the window geometry is unavailable.
                    self.clearFeedback()
                    if case .offscreen = picture { self.recoverObservedWindow() }
                }
            }
        }
    }

    nonisolated private static func picture(
        _ target: Target, excluding: Set<CGWindowID>, decoration: String
    ) -> Resolution {
        guard
            let raw = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
                as? [[String: Any]]
        else { return .unavailable }
        let windows = raw.filter { item in
            guard let id = (item[kCGWindowNumber as String] as? NSNumber)?.uint32Value else { return false }
            return !excluding.contains(id) && item[kCGWindowName as String] as? String != decoration
                && (item[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 1 > 0
        }
        func frame(_ item: [String: Any]) -> CGRect? {
            guard let raw = item[kCGWindowBounds as String] as? [String: Any],
                let rect = CGRect(dictionaryRepresentation: raw as CFDictionary), AgentPointerGeometry.valid(rect)
            else { return nil }
            return rect
        }
        let mappedIndex = target.window.flatMap { window in
            windows.firstIndex {
                ($0[kCGWindowNumber as String] as? NSNumber)?.uint32Value == window.id
                    && ($0[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value == window.pid
            }
        }
        let index: Int
        if target.window != nil {
            guard let mappedIndex else {
                // Apps often cache dismissed panels instead of destroying
                // their WindowServer identity. Recover only from a subsequent
                // observation; invisibility alone never picks another window.
                return .offscreen
            }
            index = mappedIndex
        } else {
            guard let point = target.point,
                let found = windows.firstIndex(where: { frame($0)?.contains(point) == true })
            else { return .unavailable }
            index = found
        }
        guard let bounds = frame(windows[index]) else { return .unavailable }
        let point: CGPoint
        if let offset = target.restingOffset {
            point = AgentPointerGeometry.restingPoint(offset: offset, in: bounds)
        } else if let location = target.point {
            // A desktop coordinate initially has no window. Resolve its visual
            // surface once; subsequent ticks retain a window-local anchor.
            guard bounds.contains(location) else { return .unavailable }
            point = location
        } else {
            return .unavailable
        }
        guard let id = (windows[index][kCGWindowNumber as String] as? NSNumber)?.uint32Value,
            let pid = (windows[index][kCGWindowOwnerPID as String] as? NSNumber)?.int32Value
        else { return .unavailable }
        return .resolved(
            Picture(
                frame: bounds, point: point,
                level: (windows[index][kCGWindowLayer as String] as? NSNumber)?.intValue ?? 0, windowID: id, pid: pid))
    }

    private func draw(_ picture: Picture) {
        if panel == nil { createPanel() }
        guard let panel, let appearance else { return }
        // A new panel missed by an in-flight capture can appear on the next timer tick.
        if !panel.isVisible && NativeDecorationCapture.inProgress { return }
        let canvas = AgentPointerGeometry.canvas(picture.frame)
        let frame = AgentPointerGeometry.appKit(canvas, primaryHeight: CGDisplayBounds(CGMainDisplayID()).height)
        let newWindow = !panel.isVisible || shownWindow != picture.windowID || shownPID != picture.pid
        let movedWindow = panel.frame != frame
        let position = CGPoint(x: picture.point.x - canvas.minX, y: canvas.maxY - picture.point.y)
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        panel.setFrame(frame, display: false)
        CATransaction.commit()
        if newWindow || lastPoint != picture.point {
            let tip = CGPoint(x: frame.minX + position.x, y: frame.minY + position.y)
            appearance.orientArrow(AgentPointerGeometry.orientation(at: tip, screens: NSScreen.screens.map(\.frame)))
        }
        lastPoint = picture.point
        appearance.moveTo(
            position, animated: !newWindow && !movedWindow, appear: newWindow && !taskScoped,
            scale: panel.screen?.backingScaleFactor ?? 2)
        let now = ProcessInfo.processInfo.systemUptime
        if let direction {
            gestureUntil = now + AgentPointerAssets.feedbackScroll
            appearance.indicate(direction)
            self.direction = nil
        } else if pulsePending > 0 || releasePending {
            if dropPending {
                dropUntil = now + 0.38
                dropPending = false
            } else {
                gestureUntil = now + AgentPointerAssets.rippleDuration
                    + (pulsePending > 1 ? AgentPointerAssets.pressDoubleDuration / 2 : 0)
            }
            appearance.click(count: pulsePending, button: button)
            pulsePending = 0
            releasePending = false
        }
        updateAppearance()
        // Global cursor artwork must survive an adjacent window covering its
        // tail. Directed feedback stays next to the addressed surface.
        if physical && !handoff.update(at: ProcessInfo.processInfo.systemUptime,
                                       holding: hold.owner != nil || active, ready: true) { return }
        if physical {
            panel.level = .popUpMenu
            panel.orderFrontRegardless()
        } else {
            panel.level = NSWindow.Level(rawValue: picture.level)
            panel.order(.above, relativeTo: Int(picture.windowID))
        }
        lastPaint = ProcessInfo.processInfo.systemUptime
        if !panel.isVisible { handoff.restore() }
        shownWindow = picture.windowID
        shownPID = picture.pid
    }

    private func createPanel() {
        let panel = PointerPanel(
            contentRect: CGRect(x: 0, y: 0, width: 1, height: 1), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.title = NativeDesktopDecoration.windowTitle
        panel.isReleasedWhenClosed = false
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.animationBehavior = .none
        handoff.retirePanel = { [weak self] in
            self?.panel?.orderOut(nil)
            self?.appearance?.hide()
        }
        panel.ignoresMouseEvents = true
        panel.hidesOnDeactivate = false
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle, .transient]
        panel.setAccessibilityElement(false)
        let view = NSView()
        view.wantsLayer = true
        view.setAccessibilityElement(false)
        panel.contentView = view
        let appearance = AgentPointerAppearance()
        view.layer?.addSublayer(appearance.layer)
        self.panel = panel
        self.appearance = appearance
        Self.windowIDs.insert(CGWindowID(panel.windowNumber))
    }
}

private final class PointerPanel: NSPanel {
    // AppKit must not move the padded canvas below a menu bar or away from a screen seam.
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}
