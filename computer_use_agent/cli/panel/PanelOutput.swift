// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Serialize the complete event stream off the UI thread, including stop and model-switch commands.
final class PanelOutput {
    private let queue = DispatchQueue(label: "com.openjiuwen.cua.panel.output", qos: .userInitiated)
    private let write: (Data) throws -> Void
    private let onFailure: @MainActor () -> Void
    private var failed = false  // Accessed only on the output queue.

    init(write: @escaping (Data) throws -> Void, onFailure: @escaping @MainActor () -> Void) {
        self.write = write
        self.onFailure = onFailure
    }

    func send(_ frame: Data) {
        queue.async { [self] in
            guard !failed else { return }
            var line = frame
            line.append(10)
            // A large blocking write to a macOS FIFO can stall before the asyncio reader is notified.
            // Split the bytes, not the JSON event. Only this queue writes to the pipe.
            let chunkSize = 4096
            do {
                for start in stride(from: line.startIndex, to: line.endIndex, by: chunkSize) {
                    try write(line[start..<min(start + chunkSize, line.endIndex)])
                }
            } catch {
                // The reader may have a partial line. Never append a later event to it.
                failed = true
                DispatchQueue.main.async { [self] in onFailure() }
            }
        }
    }
}
