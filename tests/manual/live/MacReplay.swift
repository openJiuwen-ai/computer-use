// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
import Foundation

@MainActor private final class ReplayMicrophone: PanelMicrophone {
    private var onChunk: ((Data, Float) -> Void)?

    func start(
        onChunk: @escaping (Data, Float) -> Void, onError: @escaping (String) -> Void, onReady: @escaping () -> Void
    ) {
        self.onChunk = onChunk
        onReady()
    }

    func flushAvailable() {}
    func stop() { onChunk = nil }

    func feed(_ data: Data) {
        let power = data.withUnsafeBytes { bytes in
            bytes.bindMemory(to: Int16.self).reduce(0.0) { sum, sample in
                let value = Double(sample) / 32768
                return sum + value * value
            }
        }
        onChunk?(data, Float(sqrt(power / Double(data.count / 2))))
    }
}

@main struct MacReplay {
    @MainActor static func main() async throws {
        let input = ReplayMicrophone()
        let voice = VoiceCapture(microphone: input) { frame in
            guard let data = panelFrame(frame) else { fatalError("Invalid panel frame") }
            FileHandle.standardOutput.write(data + Data([10]))
        }
        // Keep the main actor free for finalization and timeout callbacks between blocks.
        for try await line in FileHandle.standardInput.bytes.lines {
            guard let msg = try JSONSerialization.jsonObject(with: Data(line.utf8)) as? [String: Any],
                let action = msg["action"] as? String else { continue }
            if action == "decoded" { voice.decoded(msg) }
            else if let block = msg["block"] as? String, let data = Data(base64Encoded: block) { input.feed(data) }
            else if let key = msg["capture"] as? String {
                if action == "listen" { voice.start(key, realtime: false) }
                else { voice.control(action, capture: key) }
            }
        }
        voice.stop()
    }
}
