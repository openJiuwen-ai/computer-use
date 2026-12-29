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
    try task.run()
    task.waitUntilExit()
    if task.terminationStatus == 0 { exit(0) }
} catch {
    NSLog("Could not start desktop assistant: %@", error.localizedDescription)
}
let alert = NSAlert()
alert.messageText = "openJiuwen CUA 启动失败"
alert.informativeText = "请检查安装是否完整，并查看控制台中的启动日志。"
alert.runModal()
exit(1)
