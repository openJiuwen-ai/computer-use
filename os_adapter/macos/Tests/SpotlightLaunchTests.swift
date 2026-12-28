// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit
import XCTest
@testable import ComputerUseDriver

final class SpotlightLaunchTests: XCTestCase {
    func testSpotlightIsSeparateFromActivationAndRequiresAnExplicitForegroundLaunch() throws {
        let value: [String: Any] = ["kind": "launch", "parameters": [:], "activateOnLaunch": true, "preferSpotlight": true]
        XCTAssertNoThrow(try NativeIntent(value, mode: "write"))
        for key in ["activateOnLaunch", "preferSpotlight"] {
            var bad = value
            bad[key] = false
            XCTAssertThrowsError(try NativeIntent(bad, mode: "write"))
        }
        var bad = value
        bad.removeValue(forKey: "activateOnLaunch")
        XCTAssertThrowsError(try NativeIntent(bad, mode: "write"))
        bad["kind"] = "reopen"
        XCTAssertThrowsError(try NativeIntent(bad, mode: "write"))
    }
}

extension SpotlightLaunchTests {
    @MainActor func testSelectionRequiresTheExactCurrentQueryAndAnApplicationResult() {
        let application = "Identifier:ResultCell,Section:0,Row:0,Bundle:com.apple.applications"
        XCTAssertTrue(SpotlightPanel.matches("词典", query: "词典", identifier: application, title: "词典"))
        XCTAssertFalse(SpotlightPanel.matches("词典", query: "词", identifier: application, title: "词典"))
        XCTAssertFalse(SpotlightPanel.matches("词典", query: "词典", identifier: application, title: "词典工具"))
        for source in ["com.apple.helpviewer", "com.apple.applications.extra", "com.apple.Safari"] {
            let row = "Identifier:ResultCell,Section:0,Row:0,Bundle:\(source)"
            XCTAssertFalse(SpotlightPanel.matches("词典", query: "词典", identifier: row, title: "词典"))
        }
        XCTAssertFalse(SpotlightPanel.matches("词典", query: "词典", identifier: nil, title: "词典"))
    }

    @MainActor func testDisabledOrReassignedShortcutIsNotSent() throws {
        func enabled(_ code: Int, _ modifiers: Int) -> Bool {
            SpotlightPanel.shortcutEnabled(["64": ["enabled": true, "value": ["parameters": [65535, code, modifiers]]]])
        }
        let chord = try Input.chord("super+space")
        XCTAssertEqual(chord.code, 49)
        XCTAssertEqual(chord.modifiers, ["super"])
        XCTAssertTrue(SpotlightPanel.shortcutEnabled(nil))
        XCTAssertTrue(enabled(49, 1 << 20))
        XCTAssertFalse(enabled(49, 1 << 18))
        XCTAssertFalse(enabled(36, 1 << 20))
        XCTAssertFalse(SpotlightPanel.shortcutEnabled(["64": ["enabled": false]]))
    }

    func testMetadataQueriesAreLiteralAndCannotBroadenTheSearch() {
        for name in ["", "Clock\n", "*", "A?", "A\\B", "A\" || kMDItemDisplayName == \"B"] {
            XCTAssertTrue(SpotlightIndex.applicationPaths(named: name).isEmpty)
        }
    }

    func testSpotlightRequiresCompleteAbsolutePathsForEveryMatch() {
        let app = "/Applications/Editor.app"
        for incomplete: String? in [nil, "", "Editor.app"] {
            XCTAssertTrue(SpotlightIndex.installationPaths([app, incomplete]).isEmpty)
        }
    }

    func testSpotlightDeduplicatesPathsButKeepsDistinctInstallations() {
        let app = "/Applications/Editor.app"
        let other = "/Applications/Tools/Editor.app"
        let hits: [String?] = [app, "/Applications/./Editor.app", other]
        XCTAssertEqual(SpotlightIndex.installationPaths(hits), [app, other])
    }

    @MainActor func testAfterReturnOnlyObserveRegistrationAndKeepUncertaintyOnTimeout() async throws {
        var observations = 0
        let app = try await NativeLaunchUnit.awaitSubmittedLaunch(registered: nil, check: {}, lookup: {
            observations += 1
            return NSRunningApplication.current
        })
        XCTAssertEqual(observations, 1)
        XCTAssertTrue(app.isEqual(NSRunningApplication.current))
        do {
            _ = try await NativeLaunchUnit.awaitSubmittedLaunch(registered: nil, check: {}, lookup: { nil }, timeout: 0)
            XCTFail("Unconfirmed Return must not produce a launch receipt")
        } catch let error as DriverError {
            XCTAssertEqual(error.code, .executionUnknown)
            XCTAssertEqual(error.effect, .possible)
        }
        do {
            _ = try await NativeLaunchUnit.awaitSubmittedLaunch(registered: nil, check: { throw CancellationError() },
                lookup: { XCTFail("The cancelled operation must not poll again"); return nil })
            XCTFail("Cancellation must end registration polling")
        } catch is CancellationError {}
    }
}

extension SpotlightLaunchTests {
    @MainActor func testRefreshCanTemporarilyHideFocusButCannotAuthorizeReturnWhileUnfocused() async throws {
        let receipt = NativeExecutionReceipt(target: [:], onEffect: {})
        let route = SpotlightLaunch(receipt: receipt, check: {}, onDispatch: { XCTFail("Polling must not send Return") })
        var samples = 0, selections = 0
        let ready = try await route.waitForSelection(
            focused: {
                samples += 1
                return samples >= 2
            },
            selected: {
                selections += 1
                return true
            })
        XCTAssertTrue(ready)
        XCTAssertEqual(samples, 2)
        XCTAssertEqual(selections, 1)
        XCTAssertEqual(receipt.dispatch, "notDispatched")
    }
}
