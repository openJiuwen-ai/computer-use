// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativePairedClickWindowReadTests: XCTestCase {
    func testCompletedOriginalClickPublishesChangedDocumentAndSameTitleOverlayOnFirstMatchingRead() async throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let input = NativeChromiumWindowRead.Input(process: process, window: 6819)
        let updates = NativeChromiumWindowRead(), scope = "original"
        var document = "old board", tree = document, queries = 0
        let click = try NativePointerIntent(unit: "pointer_sequence", kind: "click", parameters: [:], foreground: false, element: true)
        let sequence = try NativePointerEvents(request: click, from: CGPoint(x: 32, y: 42), to: nil,
            viewport: CGSize(width: 128, height: 128), source: XCTUnwrap(CGEventSource(stateID: .privateState)),
            windowID: input.window, positionBeforeGesture: false)
        func fullRead(_ window: CGWindowID) -> String {
            updates.observe(scope, target: { .init(process: process, window: window) }) { _ in
                queries += 1
                tree = document
                return .queried
            }
            return tree
        }
        // No desktop input: inject only the transport. Receipt timing uses the driver's real pair implementation.
        for next in ["new board", "old board", "overlay in the same board"] {
            var posted = [CGEventType]()
            let prior = tree
            try await sequence.deliver(check: { _, _ in }, post: { event, _ in
                posted.append(event.type)
                if event.type == .leftMouseDown { XCTAssertEqual(fullRead(6819), prior) }
                if event.type == .leftMouseUp { document = next }
            }, canRelease: { true }, skipped: { XCTFail() }, onDispatch: {}, onPosted: {}, onPairedGestureDelivered: {
                updates.recordPairedClick(click, input: input, scope: scope, recipientPID: process.pid,
                                          recipientWindow: 6819, remote: false)
            })
            XCTAssertEqual(posted, [.leftMouseDown, .leftMouseUp])
            XCTAssertEqual(fullRead(6820), prior)
            XCTAssertEqual(fullRead(6819), next)
            XCTAssertEqual(fullRead(6819), next)
        }
        XCTAssertEqual(queries, 3)
    }

    func testSiblingRemoteAndOtherGestureDoNotCreateOriginalWindowRead() throws {
        let process = try XCTUnwrap(NativeProcessIdentity.read(getpid()))
        let input = NativeChromiumWindowRead.Input(process: process, window: 6819)
        let updates = NativeChromiumWindowRead()
        for (count, button, pid, window, remote) in [(1, "left", process.pid, CGWindowID(6820), false),
                (1, "left", process.pid + 1, 6819, false), (1, "left", process.pid, 6819, true),
                (2, "left", process.pid, 6819, false), (1, "right", process.pid, 6819, false)] {
            let click = try NativePointerIntent(unit: "pointer_sequence", kind: "click",
                parameters: ["count": count, "button": button], foreground: false, element: true)
            updates.recordPairedClick(click, input: input, scope: "original", recipientPID: pid,
                                      recipientWindow: window, remote: remote)
            updates.observe("original", target: { input }) { _ in XCTFail("unrelated completion"); return .queried }
        }
    }
}
