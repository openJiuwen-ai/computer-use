// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import XCTest
@testable import ComputerUseDriver

final class RunningApplicationHintTests: XCTestCase {
    func testAnApplicationHintIsNotALaunchRequestOrAnInstallationScope() {
        let base = ["kind": "applications", "runningHint": "org.example.editor"] as [String: Any]
        XCTAssertNoThrow(try NativeInspectQuery(base))
        for (key, value) in ["path": "/Editor.app", "installation": "id", "includeEnded": true,
                             "windowSummary": true] as [String: Any] {
            var invalid = base
            invalid[key] = value
            XCTAssertThrowsError(try NativeInspectQuery(invalid))
        }
    }
}

extension RunningApplicationHintTests {
    private func rows(_ hint: String, _ match: (Int) -> Void) -> [String] {
        let owners = [
            ApplicationCatalog.Running(id: "owner-1", url: nil, identifier: "editor.id", name: "Document"),
            ApplicationCatalog.Running(id: "owner-2", url: nil, identifier: "editor.id", name: "Document"),
            ApplicationCatalog.Running(id: "other", url: nil, identifier: "other.id", name: "editor.id"),
            ApplicationCatalog.Running(id: "nfc", url: nil, identifier: "éditor", name: "Document"),
        ]
        var visits = 0
        let entries = ApplicationCatalog.list(
            roots: [URL(fileURLWithPath: "/unavailable-root")], running: owners, runningHint: hint
        ) {
            visits += 1
            return false
        }
        match(visits)
        return entries.map(\.id).sorted()
    }

    func testExactIdentifierReturnsBothInstancesBeforeAnIncompleteInstallationScan() {
        XCTAssertEqual(rows("editor.id") { XCTAssertEqual($0, 0) }, ["owner-1", "owner-2"])
        XCTAssertEqual(rows("owner-2") { XCTAssertEqual($0, 0) }, ["owner-2"])
        XCTAssertEqual(rows("other.id") { XCTAssertEqual($0, 0) }, ["other"])
    }

    func testNamesAndNonExactIdentifiersStillNeedTheFullCatalogue() {
        for hint in ["Document", "EDITOR.ID", "absent", "e\u{301}ditor"] {
            XCTAssertEqual(rows(hint) { XCTAssertGreaterThan($0, 0) }, ["nfc", "other", "owner-1", "owner-2"])
        }
    }
}

extension RunningApplicationHintTests {
    func testMissingLocationOfALiveInstanceCannotMakeAnInstallationTheExclusiveIdentifier() throws {
        let fm = FileManager.default
        let root = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let contents = root.appendingPathComponent("Document.app/Contents")
        try fm.createDirectory(at: contents.appendingPathComponent("MacOS"), withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: root) }
        let identifier = "local.fixture.Document"
        let plist = ["CFBundleIdentifier": identifier, "CFBundleExecutable": "Document", "CFBundlePackageType": "APPL"]
        try PropertyListSerialization.data(fromPropertyList: plist, format: .xml, options: 0)
            .write(to: contents.appendingPathComponent("Info.plist"))
        let executable = contents.appendingPathComponent("MacOS/Document")
        try Data().write(to: executable)
        try fm.setAttributes([.posixPermissions: 0o755], ofItemAtPath: executable.path)
        let app = ApplicationCatalog.Running(id: "active", url: nil, identifier: identifier, name: "Document")
        let all = ApplicationCatalog.list(roots: [root], running: [app])
        let installed = try XCTUnwrap(all.first { !$0.isRunning })
        XCTAssertEqual(installed.id, installed.path)
        XCTAssertEqual(all.filter(\.isRunning).map(\.id), ["active"])
        let hinted = ApplicationCatalog.list(roots: [root], running: [app], runningHint: identifier)
        XCTAssertEqual(hinted.map(\.id), ["active"])
        XCTAssertEqual(ApplicationCatalog.list(roots: [root], running: []).first?.id, identifier)
    }
}
