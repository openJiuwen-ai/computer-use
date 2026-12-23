// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// swiftc computer_use_agent/cli/panel/PanelOutput.swift tests/native/realtime/PanelOutputTests.swift -o /tmp/panel-output
import Foundation

@main struct PanelOutputTests {
    static func main() {
        // Delay the first write until the UI has queued the control messages behind a full-size frame.
        let resume = DispatchSemaphore(value: 0)
        let done = DispatchSemaphore(value: 0)
        var received = Data()
        var largest = 0
        let frames = [Data(repeating: 65, count: 65535), Data("finish".utf8), Data("cancel".utf8)]
        let expected = frames.reduce(into: Data()) { bytes, frame in
            bytes.append(frame)
            bytes.append(10)
        }
        let output = PanelOutput { bytes in
            if received.isEmpty {
                precondition(resume.wait(timeout: .now() + 2) == .success, "A slow reader blocked the UI")
            }
            largest = max(largest, bytes.count)
            received.append(bytes)
            if received.count >= expected.count { done.signal() }
        } onFailure: {
            preconditionFailure("Unexpected output error")
        }
        for frame in frames { output.send(frame) }
        resume.signal()
        precondition(done.wait(timeout: .now() + 2) == .success)
        precondition(largest <= 4096, "Large FIFO writes can stall the macOS event reader")
        precondition(received == expected, "Frames must stay intact and ordered across write boundaries")
    }
}
