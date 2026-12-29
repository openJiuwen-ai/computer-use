// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import AppKit
import Foundation

// Launch only the interpreter and UI shipped in this signed bundle.
let home = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources")
let task = Process()
task.executableURL = home.appendingPathComponent("python/bin/python3.12")
task.arguments = ["-IB", "-m", "computer_use_agent.cli.live", "--async-agent"]
var environment = ProcessInfo.processInfo.environment
environment["JIUWEN_CUA_DESKTOP_ROOT"] = home.path
task.environment = environment
do {
    let workspace = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".computer-use/agent")
    try FileManager.default.createDirectory(at: workspace, withIntermediateDirectories: true)
    task.currentDirectoryURL = workspace
    try task.run()
    task.waitUntilExit()
    if task.terminationStatus == 0 { exit(0) }
} catch {
    NSLog("Could not start desktop assistant: %@", error.localizedDescription)
}
let alert = NSAlert()
let english = Locale.preferredLanguages.first?.hasPrefix("en") == true
alert.messageText = english ? "Could not start openJiuwen CUA" : "openJiuwen CUA 启动失败"
alert.informativeText = english ? "Check the installation and review the startup logs in Console." : "请检查安装是否完整，并查看控制台中的启动日志。"
alert.runModal()
exit(1)
