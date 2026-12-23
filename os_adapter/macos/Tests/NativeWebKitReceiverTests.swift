// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import ApplicationServices
import XCTest
@testable import ComputerUseDriver

@MainActor final class NativeWebKitReceiverTests: XCTestCase {
    func testLocalActivityChecksTheOriginalScopeAndReobservesTheReceiverBeforeFocusing() async throws {
        for becomesReady in [true, false] {
            var steps: [String] = []
            let ready = try await NativeReceiverPreparation.readyBeforeFocus(
                check: { steps.append("validate") },
                ready: {
                    steps.append("receiver")
                    return steps.contains("notification") && becomesReady
                }, beforeFocus: { check in
                    try check()
                    steps.append("notification")
                    return true
                })
            XCTAssertEqual(steps, ["receiver", "validate", "notification", "validate", "receiver"])
            XCTAssertEqual(ready, becomesReady)
        }
    }

    func testReceiverSamplesOneInitialWindowAndRechecksAfterLocalPreparation() async throws {
        let original = AXUIElementCreateApplication(1101)
        let other = AXUIElementCreateApplication(1102)
        let receiver = NativeReceiverPreparation(application: .current, window: original, element: nil)
        for changed in [false, true] {
            var checks = 0, reads = 0, validations = 0, preparations = 0, probes = 0
            let queries = NativeReceiverPreparation.WindowQueries(
                validate: { _ in validations += 1 },
                receiver: { window, _ in
                    reads += 1
                    return preparations == 0 ? window : other
                })
            do {
                try await receiver.prepare(
                    check: { checks += 1 }, ready: { probes += 1; return !changed || preparations > 0 },
                    onPreparation: { _ in XCTFail("no focus mutation expected") },
                    beforeFocus: { check in
                        try check()
                        preparations += 1
                        return true
                    }, queries: queries)
                XCTAssertFalse(changed)
            } catch let error as DriverError {
                XCTAssertTrue(changed)
                XCTAssertEqual(error.code, .staleTarget)
            }
            XCTAssertEqual(checks, changed ? 3 : 1)
            XCTAssertEqual(reads, checks)
            XCTAssertEqual(validations, checks)
            XCTAssertEqual(preparations, changed ? 1 : 0)
            XCTAssertEqual(probes, 1)
        }
    }

    func testWebEditorCanSelectItsContentsWithoutPreparingAnAlreadyConfirmedWindowAgain() {
        func window(_ kind: NativeKeyboardIntent.Kind, _ selection: NativeReplacementUnit.Selection?,
                    local: CGWindowID? = nil, web: CGWindowID? = 17) -> CGWindowID? {
            NativePreparedWebEditor.commandWindow(kind: kind, replacement: selection, local: local, web: web)
        }
        XCTAssertEqual(window(.replace, .selectAll), 17)
        XCTAssertNil(window(.replace, .selectAll, web: nil))
        for kind in [NativeKeyboardIntent.Kind.paste, .key, .focus, .insert] {
            XCTAssertNil(window(kind, .selectAll))
            XCTAssertEqual(window(kind, nil, local: 24), 24)
        }
        for selection in [NativeReplacementUnit.Selection.range, .shortcut, .structuredScalarShortcut,
                          .protectedShortcut, .markers] {
            XCTAssertNil(window(.replace, selection))
            XCTAssertEqual(window(.replace, selection, local: 24), 24)
        }
        XCTAssertEqual(window(.replace, .selectAll, local: 24), 24)
    }

    func testLocallyActiveOriginalWebEditorCanUseItsObservedWindowWithoutASecondPreparation() {
        let original = AXUIElementCreateApplication(7450)
        let window = AXUIElementCreateApplication(7451)
        let peer = AXUIElementCreateApplication(7452)
        func process(_ birth: UInt64) -> NativeProcessIdentity {
            .init(pid: 7450, parent: 1, seconds: birth, microseconds: 0, executable: "/helper")
        }
        let prepared = NativePreparedWebEditor(editor: original, window: window, provider: process(1))
        func ready(
            editor: AXUIElement? = nil, target: AXUIElement? = nil, focused: AXUIElement?,
            active: Bool? = true, pending: Bool = false, birth: UInt64? = 1
        ) -> Bool {
            prepared.confirmsWindow(
                for: editor ?? original, in: target ?? window, focusedWindow: focused, active: active,
                awaitingTitle: pending, currentProvider: birth.map(process))
        }
        XCTAssertTrue(ready(focused: window))
        XCTAssertFalse(ready(editor: peer, focused: window))
        XCTAssertFalse(ready(target: peer, focused: peer))
        XCTAssertFalse(ready(focused: peer))
        XCTAssertFalse(ready(focused: nil))
        XCTAssertFalse(ready(focused: window, active: false))
        XCTAssertFalse(ready(focused: window, active: nil))
        XCTAssertFalse(ready(focused: window, pending: true))
        XCTAssertFalse(ready(focused: window, birth: nil))
        XCTAssertFalse(ready(focused: window, birth: 2))
    }

    func testReadyReceiverDoesNotRequestLocalActivity() async throws {
        let ready = try await NativeReceiverPreparation.readyBeforeFocus(
            check: {}, ready: { true }, beforeFocus: { _ in
                XCTFail("An existing receiver needs no additional preparation")
                return false
            })
        XCTAssertTrue(ready)
    }

    func testUnavailableOptionalActivityKeepsOrdinaryFocusAvailable() async throws {
        var reads = 0
        let ready = try await NativeReceiverPreparation.readyBeforeFocus(
            check: {}, ready: { reads += 1; return false }, beforeFocus: { _ in false })
        XCTAssertFalse(ready)
        XCTAssertEqual(reads, 1)
    }

    func testCancellationAfterLocalActivityEndsPreparation() async throws {
        do {
            _ = try await NativeReceiverPreparation.readyBeforeFocus(
                check: { throw CancellationError() }, ready: { false }, beforeFocus: { _ in true })
            XCTFail("The original preparation cannot continue after cancellation")
        } catch is CancellationError {}
    }
}
