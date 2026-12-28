// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Only the process entry point wires up the optional subscriber.
@MainActor enum AgentPointer {
    static func connect() -> NativePointerActivity {
        guard ProcessInfo.processInfo.environment["COMPUTER_USE_POINTER"] != "0",
              let executable = Bundle.main.executableURL, executable.lastPathComponent == "computer-use-driver"
        else { return NativePointerActivity() }
        let (events, sink) = AsyncStream<NativePointerActivity.Event>.makeStream(bufferingPolicy: .bufferingNewest(32))
        Task.detached(priority: .utility) { await AgentPointerPublisher.forward(events, executable: executable) }
        return NativePointerActivity(sink)
    }
}
