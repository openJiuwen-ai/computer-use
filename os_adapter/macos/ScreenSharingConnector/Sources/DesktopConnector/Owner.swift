// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import AppKit

struct SingleConnection {
    let id: UUID
    private(set) var status = Status()

    init(id: UUID = UUID()) { self.id = id }

    /// Only the first accepted request gets permission to open a network connection.
    mutating func begin(_ account: String) throws -> UUID? {
        if status.state == .connecting || status.state == .connected {
            guard status.account == account else { throw ConnectorError("已有另一个账号的连接。") }
            return nil
        }
        guard status.state == .disconnected else { throw ConnectorError(status.detail ?? "连接器正在退出。") }
        status = Status(state: .connecting, account: account, connectionID: id, pid: getpid())
        return id
    }

    mutating func ready(_ id: UUID) {
        if status.connectionID == id, status.state == .connecting { status.state = .connected }
    }

    mutating func fail(_ id: UUID, _ detail: String) {
        if status.connectionID == id, status.state != .stopping {
            status.state = .failed
            status.detail = detail
        }
    }

    mutating func stop(_ id: UUID?) throws {
        guard let id, status.connectionID == id else { throw ConnectorError("连接 ID 已过期。") }
        status.state = .stopping
    }
}

@MainActor final class Owner: NSObject, NSApplicationDelegate, NSWindowDelegate {
    private var lifecycle: SingleConnection
    private let account: String
    private var control: ControlServer?
    private var item: NSStatusItem?
    private let statusLine = NSMenuItem()
    private let viewItem = NSMenuItem(title: "查看桌面", action: #selector(showDesktop), keyEquivalent: "")
    private var window: NSWindow?
    private var imageView: NSImageView?
    private var waiting: NSTextField?
    private var stream: DesktopStream?
    private var deadline: Task<Void, Never>?

    init(account: String, id: UUID) {
        self.account = account
        lifecycle = SingleConnection(id: id)
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        do { control = try ControlServer { [unowned self] request in self.handle(request) } } catch {
            NSApp.terminate(nil)
            return
        }
        do { if let id = try lifecycle.begin(account) { open(account, id: id) } } catch { NSApp.terminate(nil) }
    }

    private func handle(_ request: Request) -> Reply {
        do {
            switch request.action {
            case .status: break
            case .connect:
                guard let account = request.account else { throw ConnectorError("缺少目标账号。") }
                try Credentials.validate(account)
                if let id = try lifecycle.begin(account) { open(account, id: id) }
            case .disconnect:
                try lifecycle.stop(request.connectionID)
                terminate()
            }
            return Reply(status: lifecycle.status)
        } catch { return Reply(status: lifecycle.status, error: error.localizedDescription) }
    }

    private func open(_ account: String, id: UUID) {
        if item == nil { createMenu() }
        refresh()
        let session = DesktopStream { [weak self] image in
            guard let self, self.lifecycle.status.connectionID == id, let window = self.window, window.isVisible,
                !window.isMiniaturized
            else { return }
            self.imageView?.image = NSImage(cgImage: image, size: .zero)
            self.waiting?.isHidden = true
        }
        stream = session
        deadline?.cancel()
        deadline = Task { [weak self] in
            do { try await Task.sleep(for: .seconds(30)) } catch { return }
            guard let self, self.lifecycle.status.connectionID == id, self.lifecycle.status.state == .connecting else {
                return
            }
            self.failed(id, "等待独立桌面登录超时。")
        }
        Task { [weak self] in
            do {
                try await session.run(account: account) { [weak self] in
                    guard let self, self.lifecycle.status.connectionID == id else { return }
                    self.deadline?.cancel()
                    self.lifecycle.ready(id)
                    self.refresh()
                }
            } catch { self?.failed(id, error.localizedDescription) }
        }
    }

    private func failed(_ id: UUID, _ detail: String) {
        guard lifecycle.status.connectionID == id,
            lifecycle.status.state == .connected || lifecycle.status.state == .connecting
        else { return }
        deadline?.cancel()
        stream?.wire.close()
        lifecycle.fail(id, detail)
        refresh()
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
            guard let self, self.lifecycle.status.connectionID == id, self.lifecycle.status.state == .failed else {
                return
            }
            self.terminate()
        }
    }

    private func createMenu() {
        let statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item = statusItem
        if let image = Bundle.main.image(forResource: "OrigamiPlaneMenuBarTemplate") {
            image.isTemplate = true
            image.size = NSSize(width: 20, height: 20)
            statusItem.button?.image = image
        } else {
            statusItem.button?.title = "桌"
        }
        statusItem.button?.setAccessibilityLabel("桌面连接器")
        let menu = NSMenu()
        menu.autoenablesItems = false
        statusLine.isEnabled = false
        menu.addItem(statusLine)
        menu.addItem(.separator())
        viewItem.target = self
        menu.addItem(viewItem)
        let stop = NSMenuItem(title: "断开并退出", action: #selector(userDisconnect), keyEquivalent: "")
        stop.target = self
        menu.addItem(stop)
        statusItem.menu = menu
    }

    private func refresh() {
        let status = lifecycle.status
        let label: String
        switch status.state {
        case .connecting: label = "正在连接"
        case .connected: label = "已连接"
        case .stopping: label = "正在断开"
        case .failed: label = status.detail ?? "连接已关闭"
        case .disconnected: label = "未连接"
        case .unresponsive: label = "无响应"
        }
        statusLine.title = "\(status.account ?? "") · \(label)"
        item?.button?.toolTip = statusLine.title
        viewItem.isEnabled = status.state == .connected
    }

    @objc private func userDisconnect() {
        guard (try? lifecycle.stop(lifecycle.status.connectionID)) != nil else { return }
        terminate()
    }

    private func terminate() {
        deadline?.cancel()
        stream?.wire.close()
        // Let a synchronous local disconnect request receive its acknowledgement.
        DispatchQueue.main.async { NSApp.terminate(nil) }
    }

    func applicationWillTerminate(_ notification: Notification) {
        stream?.wire.close()
        if let item { NSStatusBar.system.removeStatusItem(item) }
    }

    @objc private func showDesktop() {
        guard lifecycle.status.state == .connected else { return }
        if window == nil {
            let bounds = NSRect(x: 0, y: 0, width: 850, height: 460)
            let view = NSView(frame: bounds)
            let picture = NSImageView(frame: bounds)
            picture.autoresizingMask = [.width, .height]
            picture.imageScaling = .scaleProportionallyUpOrDown
            view.addSubview(picture)
            let hint = NSTextField(labelWithString: "正在读取桌面…")
            hint.translatesAutoresizingMaskIntoConstraints = false
            view.addSubview(hint)
            NSLayoutConstraint.activate([
                hint.centerXAnchor.constraint(equalTo: view.centerXAnchor),
                hint.centerYAnchor.constraint(equalTo: view.centerYAnchor)
            ])
            let win = NSWindow(
                contentRect: bounds, styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered,
                defer: false)
            win.isReleasedWhenClosed = false
            win.title = "\(lifecycle.status.account ?? "") 的桌面"
            win.contentView = view
            win.delegate = self
            win.center()
            window = win
            imageView = picture
            waiting = hint
        }
        if window?.isMiniaturized == true { window?.deminiaturize(nil) }
        window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        setPreview(true)
    }

    private func setPreview(_ visible: Bool) {
        guard let stream, let id = lifecycle.status.connectionID else { return }
        if !visible {
            imageView?.image = nil
            waiting?.isHidden = false
        }
        Task { [weak self] in
            do { try await stream.preview(visible) } catch { self?.failed(id, error.localizedDescription) }
        }
    }

    func windowWillClose(_ notification: Notification) { setPreview(false) }
    func windowDidMiniaturize(_ notification: Notification) { setPreview(false) }
    func windowDidDeminiaturize(_ notification: Notification) { setPreview(true) }
}
