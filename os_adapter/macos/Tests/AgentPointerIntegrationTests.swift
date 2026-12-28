// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
@preconcurrency import ScreenCaptureKit
import XCTest

@testable import ComputerUseDriver

/// Run only on a local logged-in Mac. No user input or screenshots are saved.
final class AgentPointerIntegrationTests: XCTestCase {
    override func setUpWithError() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["CUA_POINTER_INTEGRATION"] == "1")
    }

    @MainActor func testRendererIsNotSelectableEvenBeforeItCreatesAWindow() async throws {
        let executable = Bundle(for: Self.self).bundleURL.deletingLastPathComponent()
            .appendingPathComponent("computer-use-driver")
        let (stream, sink) = AsyncStream<NativePointerActivity.Event>.makeStream()
        let relay = Task.detached { await AgentPointerPublisher.forward(stream, executable: executable) }
        defer { sink.finish(); relay.cancel() }
        sink.yield(.begin(1, kind: "click", key: nil, global: false, button: "left", count: 1, direction: nil))
        sink.yield(.finish(1, true))
        var renderer: NSRunningApplication?
        for _ in 0..<100 {
            renderer = NSWorkspace.shared.runningApplications.first {
                $0.executableURL == executable && NativeProcessIdentity.read($0.processIdentifier)?.parent == getpid()
                    && $0.activationPolicy == .accessory
            }
            if renderer != nil { break }
            try await Task.sleep(for: .milliseconds(40))
        }
        let child = try XCTUnwrap(renderer)
        let directory = ApplicationDiscovery()
        XCTAssertNil(directory.selector(for: child))
        XCTAssertNil(directory.nativeEntry(for: child))
        let front = try XCTUnwrap(NSWorkspace.shared.frontmostApplication)
        let frontID = try XCTUnwrap(directory.selector(for: front))
        let catalogue = directory.nativeApplications(windowSummary: true, continuing: { false })
        let entry = try XCTUnwrap(catalogue.first { $0["id"] as? String == frontID })
        XCTAssertNotNil(entry["windowSummary"])
        XCTAssertTrue(entry["isRunning"] as? Bool == true)
    }

    @MainActor func testDesktopPixelsExcludeFirstAndReturningPointer() async throws {
        try XCTSkipUnless(CGPreflightScreenCaptureAccess())
        let screen = CGDisplayBounds(CGMainDisplayID())
        let area = CGRect(x: 80, y: 120, width: 160, height: 160)
        let panel = NSPanel(contentRect: AgentPointerGeometry.appKit(area, primaryHeight: screen.height),
                            styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.isReleasedWhenClosed = false
        panel.hasShadow = false
        panel.backgroundColor = .white
        panel.ignoresMouseEvents = true
        panel.level = .floating
        panel.orderFrontRegardless()
        let pointer = AgentPointerDisplay()
        defer { pointer.stop(); panel.close() }
        let surface = AgentPointerSurface(id: CGWindowID(panel.windowNumber), pid: getpid(), frame: area)
        let geometry = try DesktopCapture.geometry()
        let center = geometry.rect(area)
        let sample = CGRect(x: floor(center.midX) - 40, y: floor(center.midY) - 40, width: 80, height: 80)
        func pixels(_ png: String?) throws -> Data {
            let data = try XCTUnwrap(png.flatMap { Data(base64Encoded: $0) })
            let image = try XCTUnwrap(NSBitmapImageRep(data: data)?.cgImage?.cropping(to: sample))
            return try XCTUnwrap(image.dataProvider?.data as Data?)
        }
        try await Task.sleep(for: .milliseconds(200))
        let baseline = try await DesktopCapture.localPixels(geometry)
        let clean = try pixels(baseline.png)
        for _ in 0..<2 {
            let first = try await DesktopCapture.localPixels(geometry) { exclude, visibleOnly in
                let snapshot = try await ScreenCaptureReply.catalogue(exclude, onScreenWindowsOnly: visibleOnly)
                pointer.accept(.init(kind: .begin, generation: 1, global: false))
                pointer.accept(.init(kind: .aim, generation: 1, window: surface,
                                     point: CGPoint(x: area.midX, y: area.midY), pulses: 1))
                try await Task.sleep(for: .milliseconds(450))
                return snapshot
            }
            XCTAssertTrue(try pixels(first.png) == clean, "pointer created after enumeration leaked into PNG")
            try await Task.sleep(for: .milliseconds(400))
            let windows = try await ScreenCaptureReply.catalogue(false, onScreenWindowsOnly: true).windows
            XCTAssertTrue(windows.contains {
                $0.title == NativeDesktopDecoration.windowTitle && $0.owningApplication?.processID == getpid()
            })
            XCTAssertTrue(windows.contains { $0.windowID == surface.id })
            let next = try await DesktopCapture.localPixels(geometry)
            XCTAssertTrue(try pixels(next.png) == clean, "visible pointer leaked into PNG")
            pointer.stop()
        }
    }
}
