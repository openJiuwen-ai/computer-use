// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
// An isolated browser. No script bridge, DOM export or action API. Only rendered PNGs leave this process.
import AppKit
import WebKit

final class Browser: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    private var window: NSWindow!
    private var browser: WKWebView!
    private var capturing = false
    private var timer: Timer?
    private let output = DispatchQueue(label: "frames")
    private let source = URL(fileURLWithPath: CommandLine.arguments[1]).standardizedFileURL

    func applicationDidFinishLaunching(_ notification: Notification) {
        let bounds = NSRect(x: 0, y: 0, width: 960, height: 640)
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        browser = WKWebView(frame: bounds, configuration: config)
        browser.navigationDelegate = self
        window = NSWindow(contentRect: bounds, styleMask: [.titled, .closable], backing: .buffered, defer: false)
        window.title = "Jiuwen Lab"
        window.contentView = browser
        window.isReleasedWhenClosed = false
        window.center()
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        browser.loadFileURL(source, allowingReadAccessTo: source)
        DispatchQueue.global().async {
            while let line = readLine() {
                if line == "frames" { DispatchQueue.main.async { self.startFrames() } }
            }
            DispatchQueue.main.async { NSApp.terminate(nil) }
        }
    }

    func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(action.request.url?.standardizedFileURL == source ? .allow : .cancel)
    }

    private func startFrames() {
        guard timer == nil else { return }
        timer = Timer.scheduledTimer(withTimeInterval: 1.0 / 24, repeats: true) { [weak self] _ in
            self?.sample()
        }
    }

    private func sample() {
        guard !capturing else { return }
        capturing = true
        let config = WKSnapshotConfiguration()
        config.snapshotWidth = NSNumber(value: 960 / (window.backingScaleFactor))
        config.afterScreenUpdates = true
        browser.takeSnapshot(with: config) { image, _ in
            guard let cg = image?.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
                self.capturing = false
                return
            }
            let uptime = DispatchTime.now().uptimeNanoseconds
            self.output.async {
                defer { DispatchQueue.main.async { self.capturing = false } }
                let rep = NSBitmapImageRep(cgImage: cg)
                guard let png = rep.representation(using: .png, properties: [:]) else { return }
                let header = "\(uptime) \(png.count)\n"
                FileHandle.standardOutput.write(Data(header.utf8))
                FileHandle.standardOutput.write(png)
            }
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

let app = NSApplication.shared
let delegate = Browser()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
