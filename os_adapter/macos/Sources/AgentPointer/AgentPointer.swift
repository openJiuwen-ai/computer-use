// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Only the process entry point wires up the optional subscriber.
@MainActor enum AgentPointer {
    static let mode = ProcessInfo.processInfo.environment["COMPUTER_USE_POINTER"]
    static var taskScoped: Bool { mode == "task" || mode == "follow" }

    static func connect() -> NativePointerActivity {
        guard mode != "0",
              let executable = Bundle.main.executableURL, executable.lastPathComponent == "computer-use-driver"
        else { return NativePointerActivity() }
        let (events, sink) = AsyncStream<NativePointerActivity.Event>.makeStream(bufferingPolicy: .bufferingNewest(32))
        if mode == "task" { sink.yield(.task) }
        Task.detached(priority: .utility) { await AgentPointerPublisher.forward(events, executable: executable) }
        return NativePointerActivity(sink)
    }
}
