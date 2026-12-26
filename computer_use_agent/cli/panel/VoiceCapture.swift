// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Capture lifecycle and PCM boundaries stay on the native audio clock.
@MainActor final class VoiceCapture {
    private let microphone: PanelMicrophone
    private let local: LocalDictation
    private let send: ([String: Any]) -> Void
    private var capture = ""
    private var interval: SpeechInterval?
    private var speaking = false
    private var realtime = false
    private var deadline: TimeInterval?
    private var onset: TimeInterval?
    private var initialSilence = false
    var now = { ProcessInfo.processInfo.systemUptime }
    private var detector: VoiceDetectorFactory

    init(microphone: PanelMicrophone, detector: @escaping VoiceDetectorFactory = systemVoiceDetector,
         send: @escaping ([String: Any]) -> Void) {
        self.microphone = microphone
        self.local = LocalDictation(microphone: microphone)
        self.detector = detector
        self.send = send
    }

    private func emit(_ type: String, _ fields: [String: Any] = [:]) {
        guard !capture.isEmpty else { return }
        send(fields.merging(["capture": capture, "type": type]) { _, new in new })
    }

    func start(_ key: String, realtime: Bool, activeTask: Bool = false) {
        stop()
        self.realtime = realtime
        capture = key
        initialSilence = realtime && !activeTask
        if !realtime {
            local.begin { [weak self] event in
                guard let self, self.capture == key else { return }
                switch event {
                case .ready: self.emit("ready")
                case .activity(let time, let audible, let confirmed):
                    self.track(time, audible: audible)
                    if confirmed && self.eligible {
                        self.speaking = true
                        self.emit("activity")
                    }
                case .transcript(let text, let final):
                    guard self.eligible else { return }
                    self.speaking = !final
                    if final { self.onset = nil }
                    self.emit("transcript", ["text": text, "final": final])
                case .skipped(let message):
                    self.speaking = false
                    self.onset = nil
                    self.emit("skipped", ["error": message])
                case .failure(let message): self.fail(message)
                case .finishing: break
                }
            }
            return
        }
        microphone.start(onChunk: { [weak self] data, level in
            guard let self, self.capture == key, let interval = self.interval else { return }
            if self.speaking {
                self.audio(data)
            } else {
                self.track(self.microphone.capturedAt, audible: level >= 0.001)
                guard self.eligible else { return }
            }
            interval.accept(data, level: level)
            if self.initialSilence && interval.samples >= 12 * 16000 {
                self.fail("未检测到人声，未上传音频。请重新开麦。")
                return
            }
            if self.interval === interval && interval.shouldSubmit() { self.commit() }
        }, onError: { [weak self] message in
            if self?.capture == key { self?.fail(message) }
        }, onReady: { [weak self] in
            guard let self, self.capture == key else { return }
            self.emit("ready")
            self.arm(first: true)
        })
    }

    // Decide eligibility on the capture clock. Only an onset before the deadline
    // may use the short grace period for a delayed voice detector callback.
    private func track(_ time: TimeInterval?, audible: Bool) {
        if !audible { onset = nil } else if onset == nil { onset = time ?? now() }
    }

    private var eligible: Bool {
        guard let deadline else { return true }
        return speaking || (onset ?? now()) < deadline
    }

    func resume() {
        deadline = nil
        initialSilence = false
    }

    func followUp() {
        guard !capture.isEmpty, !speaking else { return }
        deadline = now() + 5
        checkDeadline()
    }

    func checkDeadline() {
        guard let deadline, !speaking else { return }
        let left = deadline - now()
        if left <= 0 {
            microphone.flushAvailable()
            guard self.deadline == deadline, !speaking else { return }
            guard let onset, onset < deadline, left > -1.2 else {
                emit("expired")
                return
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + (left > 0 ? left : 0.05)) { [weak self] in
            guard self?.deadline == deadline else { return }
            self?.checkDeadline()
        }
    }

    private func fail(_ message: String) {
        emit("failure", ["error": message])
        stop()
    }

    private func audio(_ data: Data) {
        for start in stride(from: 0, to: data.count, by: 40000) {
            emit("pcm", ["pcm": data.dropFirst(start).prefix(40000).base64EncodedString()])
        }
    }

    private func arm(first: Bool) {
        let next = interval?.nextPause ?? SpeechPause()
        let avoidTail = interval?.endedInSilence == false
        interval?.stop()
        interval = SpeechInterval(afterSpeech: avoidTail, trimLeadIn: first, makeDetector: detector, pause: next) {
            [weak self] beginning in
            guard let self, self.eligible else { return }
            self.initialSilence = false
            self.speaking = true
            self.emit("start", ["capturedAt": self.onset ?? self.now()])
            self.audio(beginning)
        }
        interval?.onPause = { [weak self] in self?.commit() }
    }

    private func commit() {
        guard speaking else { return }
        speaking = false
        onset = nil
        emit("finish")
        arm(first: false)
    }

    func finish() {
        if !realtime { local.finish(); return }
        microphone.flushAvailable()
        commit()
    }

    func stop() {
        capture = ""
        deadline = nil
        onset = nil
        speaking = false
        interval?.stop()
        interval = nil
        local.cancel()
    }
}
