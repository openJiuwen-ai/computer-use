// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AppKit

/// Launch Services owns the microphone grants. Only the Electron main process speaks to this helper.
@main @MainActor final class NativeAdapter {
    private let parentPID: Int32
    private let output: PanelOutput
    private let microphone = Microphone()
    private lazy var speech = VoiceCapture(microphone: microphone, send: send)
    private var testPause = SpeechPause()
    private lazy var micTest = MicrophoneTest(microphone: microphone, gate: testGate, send: send)

    private lazy var foreground = ForegroundTracker(
        panel: parentPID,
        front: {
            guard let app = NSWorkspace.shared.frontmostApplication, !app.isTerminated,
                  let name = app.localizedName else { return nil }
            return .init(pid: app.processIdentifier, name: name, launch: app.launchDate)
        },
        running: { owner in
            guard let app = NSRunningApplication(processIdentifier: owner.pid) else { return false }
            return !app.isTerminated && app.launchDate == owner.launch
        },
        lookup: { pid, complete in
            DispatchQueue.global(qos: .userInitiated).async {
                // Read window metadata only. The host captures pixels after speech starts.
                let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
                    as? [[String: Any]]
                let windows = rows?.compactMap { row -> ForegroundTracker.Window? in
                    guard (row[kCGWindowOwnerPID as String] as? Int32) == pid,
                          (row[kCGWindowLayer as String] as? Int) == 0,
                          (row[kCGWindowAlpha as String] as? Double ?? 1) > 0,
                          let number = row[kCGWindowNumber as String] as? UInt32, number != kCGNullWindowID
                    else { return nil }
                    return .init(number: number, title: row[kCGWindowName as String] as? String ?? "")
                }
                DispatchQueue.main.async { complete(windows) }
            }
        })

    init(parentPID: Int32, channel: FileHandle) {
        self.parentPID = parentPID
        output = PanelOutput { bytes in try channel.write(contentsOf: bytes) } onFailure: { NSApp.terminate(nil) }
    }

    static func main() {
        let args = CommandLine.arguments
        guard args.count >= 3, let parent = Int32(args[2]) else { return }
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        address.sun_len = UInt8(MemoryLayout<sockaddr_un>.size)
        let bytes = Array(args[1].utf8) + [UInt8(0)]
        guard bytes.count <= MemoryLayout.size(ofValue: address.sun_path) else { return }
        withUnsafeMutableBytes(of: &address.sun_path) { $0.copyBytes(from: bytes) }
        let fd = socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else { return }
        let status = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                connect(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        guard status == 0 else { close(fd); return }
        let channel = FileHandle(fileDescriptor: fd, closeOnDealloc: true)
        let application = NSApplication.shared
        application.setActivationPolicy(.prohibited)
        let service = NativeAdapter(parentPID: parent, channel: channel)
        NSWorkspace.shared.notificationCenter.addObserver(
            service, selector: #selector(remember), name: NSWorkspace.didActivateApplicationNotification, object: nil)
        service.remember()
        DispatchQueue.global(qos: .userInitiated).async {
            guard let stream = fdopen(dup(fd), "r") else { exit(1) }
            var line: UnsafeMutablePointer<CChar>?
            var size = 0
            while getline(&line, &size, stream) > 0, let buffer = line {
                let data = Data(bytes: buffer, count: strlen(buffer))
                guard let frame = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { continue }
                DispatchQueue.main.async { service.receive(frame) }
            }
            free(line)
            fclose(stream)
            DispatchQueue.main.async {
                service.micTest.stop()
                service.speech.stop()
                NSApp.terminate(nil)
            }
        }
        withExtendedLifetime(service) { application.run() }
    }

    @objc private func remember() { foreground.remember() }

    private func send(_ event: [String: Any]) {
        if let data = panelFrame(event) { output.send(data) }
    }

    private func testGate(samples: Int, level: Float) -> Float {
        let onset = DictationStream.minimumOnset
        _ = testPause.accept(samples: samples, rms: level, minimumOnset: onset)
        return max(testPause.threshold, onset)
    }

    private func receive(_ frame: [String: Any]) {
        if frame["testMic"] as? Bool == true {
            if let action = frame["action"] as? String, let key = frame["capture"] as? String {
                if action == "listen" && !micTest.active { testPause = SpeechPause() }
                micTest.control(action, capture: key)
            }
            return
        }
        switch frame["action"] as? String {
        case "front":
            guard let request = frame["request"] as? String else { return }
            foreground.resolve { [weak self] result in
                var event: [String: Any] = ["type": "front", "request": request]
                switch result {
                case .success(let (owner, window)):
                    event["frontPid"] = owner.pid
                    event["frontApp"] = owner.name
                    event["frontWindow"] = window.number
                    event["frontTitle"] = window.title
                case .failure(let failure): event["frontFailure"] = failure.rawValue
                }
                self?.send(event)
            }
        case "decoded": speech.decoded(frame)
        case "listen":
            if let key = frame["capture"] as? String {
                guard !micTest.active else {
                    send(["type": "failure", "capture": key, "error": "请先结束麦克风测试。"])
                    return
                }
                speech.start(key, realtime: frame["realtime"] as? Bool == true, activeTask: frame["activeTask"] as? Bool == true)
            }
        case let action?:
            if let key = frame["capture"] as? String { speech.control(action, capture: key) }
        default: break
        }
    }
}
