// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import XCTest
@testable import ComputerUseDriver

final class FastApplicationDiscoveryTests: XCTestCase {
    func testRunningOnlyScopeIsExplicitAndDoesNotPermitAnInstallationTarget() {
        let query: [String: Any] = ["kind": "applications", "runningOnly": true]
        XCTAssertNoThrow(try NativeInspectQuery(query))
        for (key, value) in ["path": "/A.app", "installation": "id", "runningOnly": false,
                             "windowSummary": true, "runningHint": "name"] as [String: Any] {
            var invalid = query
            invalid[key] = value
            XCTAssertThrowsError(try NativeInspectQuery(invalid))
        }
    }

    @MainActor func testSwappingTheExecutableAtTheSamePathExpiresTheOldInstallation() throws {
        let fm = FileManager.default
        let root = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let url = root.appendingPathComponent("A.app")
        let contents = url.appendingPathComponent("Contents")
        let executable = contents.appendingPathComponent("MacOS/Test")
        try fm.createDirectory(at: executable.deletingLastPathComponent(), withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: root) }
        let info = ["CFBundleExecutable": "Test", "CFBundleName": "Name", "CFBundlePackageType": "APPL"]
        try PropertyListEncoder().encode(info).write(to: contents.appendingPathComponent("Info.plist"))
        try fm.copyItem(at: URL(fileURLWithPath: "/usr/bin/true"), to: executable)
        let first = try NativeInstallation(path: url.path)
        try first.validate()
        let directory = NativeDirectory(state: NativeDesktopState(), session: "retained")
        func rows(_ scope: NativeInspectQuery.ApplicationScope) throws -> [[String: Any]] {
            let response = try directory.applications(scope: scope)
            return try XCTUnwrap(response["applications"] as? [[String: Any]])
        }
        let reference = try XCTUnwrap(rows(.path(url.path)).first?["id"] as? String)
        XCTAssertEqual(try rows(.preferringRunning(reference)).compactMap { $0["id"] as? String }, [reference])
        try fm.moveItem(at: executable, to: contents.appendingPathComponent("Old"))
        try fm.copyItem(at: contents.appendingPathComponent("Old"), to: executable)
        XCTAssertThrowsError(try first.validate())
        XCTAssertThrowsError(try rows(.preferringRunning(reference))) { error in
            XCTAssertEqual((error as? DriverError)?.code, .staleTarget)
        }
        XCTAssertNotEqual(first, try NativeInstallation(path: url.path))
    }
}

extension FastApplicationDiscoveryTests {
    func testForegroundLaunchCannotBeInferredFromOtherOperations() throws {
        let intent: [String: Any] = ["kind": "launch", "parameters": [:], "activateOnLaunch": true]
        XCTAssertNoThrow(try NativeIntent(intent, mode: "write"))
        for kind in ["reopen", "focus", "click", "read"] {
            var invalid = intent
            invalid["kind"] = kind
            XCTAssertThrowsError(try NativeIntent(invalid, mode: kind == "read" ? "read" : "write"))
        }
    }
}

extension FastApplicationDiscoveryTests {
    func testParallelEnumerationPreservesAliasesDistinctInstallationsAndLiveDirectoryChanges() throws {
        let fm = FileManager.default
        let root = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try fm.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: root) }
        let count = 68
        let identifier = "org.example.shared"
        for index in 0..<count {
            let contents = root.appendingPathComponent("Bundle\(index).app/Contents")
            try fm.createDirectory(at: contents.appendingPathComponent("MacOS"), withIntermediateDirectories: true)
            let info = [
                "CFBundleIdentifier": identifier, "CFBundleName": "Alias\(index)", "CFBundleExecutable": "main",
                "CFBundleDisplayName": "Display \(index)", "CFBundlePackageType": "APPL",
            ]
            try PropertyListEncoder().encode(info).write(to: contents.appendingPathComponent("Info.plist"))
            try fm.createSymbolicLink(
                at: contents.appendingPathComponent("MacOS/main"), withDestinationURL: URL(fileURLWithPath: "/usr/bin/true"))
        }
        let first = root.appendingPathComponent("Bundle0.app")
        try fm.createSymbolicLink(at: root.appendingPathComponent("Mirror.app"), withDestinationURL: first)
        let entries = ApplicationCatalog.list(roots: [root], running: [])
        XCTAssertEqual(entries.count, count)
        XCTAssertEqual(Set(entries.map(\.id)).count, count)
        for (index, item) in entries.enumerated() {
            XCTAssertEqual(item.displayName, "Display \(index)")
            XCTAssertEqual(item.identifier, identifier)
            XCTAssertEqual(item.id, item.path)
            XCTAssertEqual(item.aliases, ["Alias\(index)", "Bundle\(index)"])
        }
        try fm.removeItem(at: first)
        let updated = ApplicationCatalog.list(roots: [root], running: [])
        XCTAssertEqual(updated.map(\.id), Array(entries.dropFirst().map(\.id)))
    }
}
