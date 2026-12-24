// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import Combine
import SwiftUI

private final class FloatingPanel: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }
}

@main @MainActor private final class DesktopPanel: NSObject, NSApplicationDelegate {
    private var panel: NSPanel?
    private var state: PanelState?
    private var resize: AnyCancellable?

    static func main() {
        let app = NSApplication.shared
        let delegate = DesktopPanel()
        app.setActivationPolicy(.accessory)
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        installMenu()
        let microphone = Microphone()
        let output = PanelOutput { bytes in
            try FileHandle.standardOutput.write(contentsOf: bytes)
        } onFailure: {
            NSApp.terminate(nil)
        }
        func send(_ event: [String: Any]) {
            guard let frame = panelFrame(event) else { return }
            output.send(frame)
        }
        let state = PanelState(
            microphone: microphone, realtime: CommandLine.arguments.contains("--realtime"), send: send)
        state.foregroundWindow = {
            guard let app = NSWorkspace.shared.frontmostApplication, app.processIdentifier != getpid(),
                let name = app.localizedName,
                let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
                    as? [[String: Any]],
                let window = rows.first(where: {
                    ($0[kCGWindowOwnerPID as String] as? Int32) == app.processIdentifier &&
                        ($0[kCGWindowLayer as String] as? Int) == 0 &&
                        ($0[kCGWindowAlpha as String] as? Double ?? 1) > 0
                })
            else { return nil }
            // The host can resolve the foreground window when this panel lacks title access.
            return SharedWindow(app: name, title: window[kCGWindowName as String] as? String ?? "")
        }
        self.state = state
        let permissions = PanelPermissions { send($0) }
        let logo = Bundle.main.url(forResource: "JiuwenCUA", withExtension: "png").flatMap { NSImage(contentsOf: $0) }
        if let logo { NSApp.applicationIconImage = logo }
        let view = NSHostingView(
            rootView: PanelView(
                state: state, permissions: permissions, logo: logo,
                releaseFocus: { [weak self] in
                    // Return keyboard focus without activating another app or hiding the controller.
                    guard let panel = self?.panel, panel.isKeyWindow else { return }
                    panel.makeFirstResponder(nil)
                    panel.orderOut(nil)
                    panel.orderFrontRegardless()
                }
            ) { NSApp.terminate(nil) })
        view.sizingOptions = []
        let window = FloatingPanel(
            contentRect: NSRect(x: 0, y: 0, width: 424, height: PanelState.panelHeight(0)),
            styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        window.title = "Jiuwen CUA"
        window.appearance = NSAppearance(named: .darkAqua)
        window.backgroundColor = .clear
        window.isOpaque = false
        window.hasShadow = true
        window.level = .floating
        window.hidesOnDeactivate = false
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        window.contentView = view
        if let screen = NSScreen.main?.visibleFrame {
            window.setFrameTopLeftPoint(NSPoint(x: screen.maxX - 450, y: screen.maxY - 42))
        } else {
            window.center()
        }
        self.panel = window
        resize = state.$question.map(PanelState.resultHeight).removeDuplicates().sink { [weak window] height in
            guard let window else { return }
            var rect = window.frame
            let top = rect.maxY
            rect.size.height = PanelState.panelHeight(height)
            rect.origin.y = top - rect.height
            if let screen = window.screen?.visibleFrame { rect.origin.y = max(rect.minY, screen.minY) }
            window.setFrame(rect, display: true)
        }
        window.orderFrontRegardless()
        permissions.start()
        DispatchQueue.global(qos: .userInitiated).async {
            while let line = readLine() {
                guard let message = try? JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any] else {
                    continue
                }
                DispatchQueue.main.async {
                    if message["type"] as? String == "permissions" {
                        permissions.receive(message)
                    } else {
                        state.receive(message)
                    }
                }
            }
            DispatchQueue.main.async { NSApp.terminate(nil) }
        }
    }

    func applicationWillTerminate(_ notification: Notification) { state?.cancel() }

    private func installMenu() {
        let main = NSMenu()
        NSApp.mainMenu = main
        let app = NSMenu()
        main.addItem(withTitle: "", action: nil, keyEquivalent: "").submenu = app
        app.addItem(withTitle: "退出", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let edit = NSMenu(title: "编辑")
        main.addItem(withTitle: "", action: nil, keyEquivalent: "").submenu = edit
        edit.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "拷贝", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
    }
}
