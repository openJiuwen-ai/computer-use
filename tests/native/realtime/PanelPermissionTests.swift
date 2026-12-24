// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// Compile with computer_use_agent/cli/panel/PanelPermissions.swift. No live permission requests.
import Foundation

@main struct PanelPermissionTests {
    @MainActor static func main() async throws {
        var sent: [[String: String]] = []
        let permissions = PanelPermissions { sent.append($0) }
        permissions.start()
        permissions.start()
        permissions.openGuide()
        precondition(sent.count == 1 && sent[0]["action"] == "check_permissions")
        precondition(permissions.checking && sent[0]["generation"] == nil)
        func reply(_ index: Int, _ extra: [String: Any]) -> [String: Any] {
            extra.merging(["type": "permissions", "request": sent[index]["request"]!]) { key, _ in key }
        }
        let missing = ["accessibility": false, "screenCapture": true, "input": false]
        let granted = ["accessibility": true, "screenCapture": true, "input": true]
        precondition(PanelPermissions.Desktop(missing)?.parentDriver == false)
        precondition(PanelPermissions.Desktop(missing.merging(["parentDriver": true]) { _, b in b })?.parentDriver == true)
        permissions.receive(["type": "permissions", "request": "stale", "error": "obsolete"])
        precondition(permissions.checking && permissions.error == nil)
        permissions.receive(reply(0, missing))
        precondition(!permissions.checking && permissions.desktop?.missing == ["辅助功能", "键鼠输入"])
        precondition(sent.count == 1, "Checking the driver must not open System Settings")
        permissions.openGuide()
        permissions.openGuide()
        precondition(sent.count == 2 && sent[1]["action"] == "open_permission_guide")
        permissions.receive(reply(1, missing))
        for _ in 0..<40 where sent.count == 2 { try await Task.sleep(nanoseconds: 100_000_000) }
        precondition(sent.count == 3 && sent[2]["action"] == "check_permissions", "Recheck without reopening the guide")
        permissions.refresh()
        permissions.receive(reply(1, ["error": "obsolete"]))
        precondition(permissions.checking)
        permissions.receive(reply(2, granted))
        permissions.openGuide()
        precondition(sent.count == 3 && permissions.desktop?.missing.isEmpty == true)
        permissions.refresh()
        permissions.receive(reply(3, ["error": "驱动暂不可用"]))
        precondition(permissions.desktop == nil && !permissions.checking && permissions.error != nil)
        permissions.refresh()
        permissions.receive(reply(4, ["accessibility": false]))
        precondition(permissions.desktop == nil && permissions.error != nil, "Partial reports cannot imply a denial")
        permissions.refresh()
        permissions.receive(reply(5, granted))
        precondition(permissions.error == nil && permissions.desktop?.missing.isEmpty == true)
    }
}
