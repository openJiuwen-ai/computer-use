// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// Capture lifecycle and PCM boundaries stay on the native audio clock.
@MainActor final class VoiceCapture {
    private let microphone: PanelMicrophone
    private let local: LocalDictation
    private let decoder: DictationDecoder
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

    init(microphone: PanelMicrophone, local: LocalDictation? = nil,
         detector: @escaping VoiceDetectorFactory = systemVoiceDetector,
         send: @escaping ([String: Any]) -> Void) {
        self.microphone = microphone
        let decoder = DictationDecoder(send: send)
        self.decoder = decoder
        self.local = local ?? LocalDictation(microphone: microphone, send: send, open: decoder.open)
        self.detector = detector
        self.send = send
    }

    private func emit(_ type: String, _ fields: [String: Any] = [:], for key: String? = nil) {
        let capture = key ?? self.capture
        guard !capture.isEmpty else { return }
        send(fields.merging(["capture": capture, "type": type]) { _, new in new })
    }

    func start(_ key: String, realtime: Bool, activeTask: Bool = false) {
        if !capture.isEmpty { mute(capture) }
        self.realtime = realtime
        capture = key
        initialSilence = realtime && !activeTask
        if !realtime {
            dictation(key)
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

    func decoded(_ frame: [String: Any]) {
        if let error = frame["error"] as? String { local.failAll(error) }
        else if let key = frame["review"] as? String { local.receiveReview(frame, for: key) }
        else { decoder.receive(frame) }
    }

    private func dictation(_ key: String) {
        var utterance = UUID().uuidString
        local.begin(key) { [weak self] event in
            guard let self else { return }
            let active = self.capture == key
            switch event {
            case .ready: if active { self.emit("ready") }
            case .activity(let time, let audible, let confirmed):
                guard active else { return }
                self.track(time, audible: audible)
                if confirmed && self.eligible {
                    self.speaking = true
                    self.emit("activity")
                }
            case .pause(let quietMs, let endSample):
                guard !active || self.eligible else { return }
                self.emit("pause", ["quietMs": quietMs, "utterance": utterance, "endSample": endSample], for: key)
            case .turnEnd(let text, let endSample):
                guard !active || self.eligible else { return }
                self.emit("transcript", [
                    "text": text, "final": true, "utterance": utterance, "endSample": endSample,
                ], for: key)
                utterance = UUID().uuidString
            case .progress(let endSample, let reset):
                guard !active || self.eligible else { return }
                var fields: [String: Any] = ["utterance": utterance, "endSample": endSample]
                if reset { fields["resetHypothesis"] = true }
                self.emit("progress", fields, for: key)
            case .transcript(let text, let final, let endSample, let reset):
                guard !active || self.eligible else { return }
                if active {
                    self.speaking = !final
                    if final { self.onset = nil }
                }
                var fields: [String: Any] = ["text": text, "final": final, "utterance": utterance]
                fields["endSample"] = endSample
                if reset { fields["resetHypothesis"] = true }
                self.emit("transcript", fields, for: key)
                if final { utterance = UUID().uuidString }
            case .skipped(let message, let selectionFailed):
                if active {
                    self.speaking = false
                    self.onset = nil
                }
                self.emit("skipped", [
                    "error": message, "utterance": utterance, "selectionFailed": selectionFailed,
                ], for: key)
                utterance = UUID().uuidString
            case .failure(let message, let draft, let limitReached):
                var fields: [String: Any] = ["error": message]
                if limitReached || draft != nil { fields["utterance"] = utterance }
                if let draft, !draft.isEmpty { fields["draft"] = draft }
                if limitReached { fields["limitReached"] = true }
                self.emit("failure", fields, for: key)
                if active { self.clear() } else { self.emit("drained", for: key) }
            case .drained(let limitReached):
                self.emit("drained", limitReached ? ["utterance": utterance, "limitReached": true] : [:], for: key)
                if active { self.clear() }
            case .finishing: break
            }
        }
    }

    func control(_ action: String, capture key: String) {
        guard !key.isEmpty else { return }
        if action == "mute" { return mute(key) }
        guard key == capture else { return }
        switch action {
        case "deadline": followUp()
        case "resume": resume()
        case "finish": finish()
        case "drain" where !realtime:
            clear()
            local.drain()
        default: break
        }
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
        if !realtime { local.cancelReview() }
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
        let key = capture
        DispatchQueue.main.asyncAfter(deadline: .now() + (left > 0 ? left : 0.05)) { [weak self] in
            guard self?.capture == key, self?.deadline == deadline else { return }
            self?.checkDeadline()
        }
    }

    private func fail(_ message: String) {
        emit("failure", ["error": message])
        mute(capture)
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

    private func mute(_ key: String) {
        if key == capture {
            clear()
            if realtime { return microphone.stop() }
        }
        local.cancel(key)
    }

    func stop() {
        if !capture.isEmpty { mute(capture) }
        local.cancelAll()
    }

    private func clear() {
        capture = ""
        deadline = nil
        onset = nil
        speaking = false
        interval?.stop()
        interval = nil
    }
}
