// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
// An isolated browser. No script bridge, DOM export or action API. The host receives only a page-ready signal.
import AppKit
import WebKit

final class Browser: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    private var window: NSWindow!
    private var browser: WKWebView!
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
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        window.center()
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        browser.loadFileURL(source, allowingReadAccessTo: source)
        DispatchQueue.global().async {
            while readLine() != nil {}
            DispatchQueue.main.async { NSApp.terminate(nil) }
        }
    }

    func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        decisionHandler(action.request.url?.standardizedFileURL == source ? .allow : .cancel)
    }

    func webView(_ view: WKWebView, didFinish navigation: WKNavigation!) {
        window.orderFrontRegardless()
        signalReady()
    }

    private func signalReady() {
        if window.isVisible && window.isOnActiveSpace && window.occlusionState.contains(.visible) {
            FileHandle.standardOutput.write(Data("ready\n".utf8))
        } else {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { [weak self] in self?.signalReady() }
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

let app = NSApplication.shared
let delegate = Browser()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
