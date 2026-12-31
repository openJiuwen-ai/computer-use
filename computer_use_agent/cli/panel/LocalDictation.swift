// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation

/// The hardware belongs to the current capture. Only the head of the queue can open a recognition task.
@MainActor final class LocalDictation {
    private let microphone: PanelMicrophone
    private let open: DictationStream.Open
    private let send: (([String: Any]) -> Void)?
    private var queue = [(key: String, stream: DictationStream)]()
    private var current: DictationStream?

    init(microphone: PanelMicrophone, send: (([String: Any]) -> Void)? = nil, open: @escaping DictationStream.Open) {
        self.microphone = microphone
        self.send = send
        self.open = open
    }

    func begin(_ key: String, report: @escaping (DictationEvent) -> Void) {
        guard queue.count < 8 else {
            report(.failure("等待转写的录音过多，本次未开麦。请稍后再试。"))
            return
        }
        let stream = DictationStream(blocked: !queue.isEmpty, report: { [weak self] event in
            guard let self else { return }
            report(event)
            switch event {
            case .failure, .drained: self.cancel(key)
            default: break
            }
        }, open: open)
        if let send {
            stream.review = { fields in
                send(fields.merging(["type": "decode", "review": key]) { _, new in new })
            }
        }
        queue.append((key, stream))
        current = stream
        microphone.start(
            onChunk: { [weak self, weak stream] data, level in
                stream?.append(data, level: level, capturedAt: self?.microphone.capturedAt)
            }, onError: { [weak stream] in stream?.fail($0) }, onReady: { [weak self, weak stream] in
                stream?.ready(inputKey: self?.microphone.inputKey ?? "")
            })
    }

    func receiveReview(_ frame: [String: Any], for key: String) {
        guard let head = queue.first, head.key == key, head.stream.review != nil else { return }
        if let event = frame["event"] as? [String: Any], let type = event["type"] as? String,
            type == "quiet_draft" || type == "low_input" {
            send?(event.merging(["capture": key]) { _, new in new })
            if type == "quiet_draft" { head.stream.cancelReviewUnlessDraining() }
        }
        if frame["done"] as? Bool == true { head.stream.reviewDone() }
    }

    func cancelReview() { current?.cancelReview() }

    func failAll(_ message: String) {
        // Fail the waiting captures first so none can be activated on a broken decoder.
        for entry in queue.reversed() { entry.stream.fail(message) }
    }

    func finish() {
        microphone.flushAvailable()
        current?.finish()
    }

    func drain() {
        guard let stream = current else { return }
        // stop delivers the converter's final samples synchronously, including a partial tap.
        current = nil
        microphone.stop()
        stream.drain()
    }

    func cancel(_ key: String) {
        guard let index = queue.firstIndex(where: { $0.key == key }) else { return }
        let stream = queue.remove(at: index).stream
        stream.cancel()
        if current === stream {
            current = nil
            microphone.stop()
        }
        if index == 0 { queue.first?.stream.activate() }
    }

    func cancelAll() {
        for entry in queue { entry.stream.cancel() }
        queue.removeAll()
        if current != nil {
            current = nil
            microphone.stop()
        }
    }
}

@MainActor protocol SpeechPhrase {
    func append(_ data: Data, pause: Bool) throws
    func finish()
    func cancel()
}

/// Only the head of the dictation queue has an active stream in the local decoder.
@MainActor final class DictationDecoder {
    private weak var active: Phrase?
    private let send: ([String: Any]) -> Void

    init(send: @escaping ([String: Any]) -> Void) { self.send = send }

    func open(_ inputKey: String, _ report: @escaping (DictationEvent) -> Void) -> SpeechPhrase {
        let phrase = Phrase(send: send, report: report)
        phrase.inputKey = inputKey
        active = phrase
        return phrase
    }

    func receive(_ frame: [String: Any]) {
        guard let phrase = active, frame["phrase"] as? String == phrase.id else { return }
        if let message = frame["skipped"] as? String {
            active = nil
            phrase.report(.skipped(message, selectionFailed: frame["selectionFailed"] as? Bool == true))
            return
        }
        let endSample = frame["endSample"] as? Int
        let reset = frame["resetHypothesis"] as? Bool == true
        if let words = frame["turnEnd"] as? String, let endSample {
            // Speaker change within a single native capture. The decoder and
            // its sample clock stay active until the actual end of the phrase.
            phrase.report(.turnEnd(words, endSample: endSample))
            return
        }
        if frame["progress"] as? Bool == true, let endSample {
            phrase.report(.progress(endSample: endSample, resetHypothesis: reset))
            return
        }
        guard let text = frame["text"] as? String, let final = frame["final"] as? Bool else { return }
        if final { active = nil }
        phrase.report(.transcript(text, final: final, endSample: endSample, resetHypothesis: reset))
    }

    @MainActor private final class Phrase: SpeechPhrase {
        let id = UUID().uuidString
        var inputKey: String?
        let report: (DictationEvent) -> Void
        let send: ([String: Any]) -> Void

        init(send: @escaping ([String: Any]) -> Void, report: @escaping (DictationEvent) -> Void) {
            self.send = send
            self.report = report
        }

        func append(_ data: Data, pause: Bool) {
            var frame: [String: Any] = ["type": "decode", "phrase": id, "pcm": data.base64EncodedString(), "pause": pause]
            frame["inputKey"] = inputKey
            inputKey = nil
            send(frame)
        }

        func finish() { send(["type": "decode", "phrase": id, "final": true]) }
        func cancel() { send(["type": "decode", "phrase": id, "cancel": true]) }
    }
}

/// Use the PCM clock, independent of window reads and UI animation.
struct SpeechPause {
    static let pauseSamples = 19200
    private static let minimum: Float = 0.01
    private var floor = minimum
    private var previous: Float = 0
    private var sustained: Float = 0
    private var background: Float = 0
    private var lastPartial = ""
    private var voiced = 0
    private var onsetPeak: Float = 0
    private(set) var quiet = 0
    private(set) var samples = 0
    private(set) var heardSpeech = false
    var audible: Bool { voiced > 0 }
    var belowFloor: Bool { previous < floor }
    var sustainedVoice: Bool { voiced >= 3200 }

    // Compare the tail with two adjacent speech chunks, not a single loud tap.
    // Cap the adjustment so a loud start does not mask softer words.
    var threshold: Float { threshold(nativeActivity: false) }

    private func threshold(nativeActivity: Bool) -> Float {
        // Native time ranges protect soft continuations independently of volume. Allow
        // a smaller drop from the speaker's level in this case, with the same noise cap.
        let ratio: Float = nativeActivity ? 0.4 : 0.25
        return max(floor, min(0.03, sustained * ratio))
    }

    mutating func accept(
        samples count: Int, rms: Float, nativeActivity: Bool = false, minimumOnset: Float = 0
    ) -> Bool {
        samples += count
        // Two low chunks give a room-level estimate. A single soft syllable can still
        // precede speech, but steady noise cannot extend a tap or mask a pause.
        if previous < minimumOnset && rms < minimumOnset {
            floor = max(floor, min(previous, rms) * 1.25)
        }
        if rms >= threshold(nativeActivity: nativeActivity) {
            voiced += count
            onsetPeak = max(onsetPeak, rms)
            quiet = 0
            background = 0
            if sustainedVoice && (heardSpeech || onsetPeak >= minimumOnset) {
                heardSpeech = true
                sustained = max(sustained, min(previous, rms))
            }
        } else {
            quiet += count
            voiced = 0
            onsetPeak = 0
            background += (rms - background) * Float(count) / Float(quiet)
            if !heardSpeech && quiet >= 3200 { floor = min(floor, max(Self.minimum, background * 1.25)) }
        }
        previous = rms
        return heardSpeech && quiet >= Self.pauseSamples
    }

    mutating func notePartial(_ text: String) {
        // A softer voice can fall below the adjusted threshold. Do not cut off
        // words that the recognizer is still adding over non-silent audio.
        guard !text.isEmpty, text != lastPartial else { return }
        lastPartial = text
        if background >= Self.minimum {
            quiet = 0
            background = 0
        }
    }

    mutating func reset() {
        // Reuse the measured pause to avoid immediately opening another phrase on room noise.
        let nextFloor = quiet >= Self.pauseSamples ? max(Self.minimum, min(0.03, background * 1.25)) : floor
        self = SpeechPause()
        floor = nextFloor
    }
}

/// Keep short leading audio, and queue the next words while DictationDecoder finalizes the previous phrase.
/// Only transcript events reach the panel. Audio stays in memory for the current session.
@MainActor final class DictationStream {
    typealias Open = (String, @escaping (DictationEvent) -> Void) -> SpeechPhrase?
    // Require one chunk at -37 dBFS in a continuous 200 ms onset. Keep softer syllables on either side.
    static let minimumOnset: Float = pow(10, -37.0 / 20)
    private static let limitSeconds = 60
    private static let timeoutSeconds = 4
    private let report: (DictationEvent) -> Void
    private let open: Open
    private var phrase: SpeechPhrase?
    private var phraseID: UUID?
    private var pause = SpeechPause()
    private enum Input {
        case audio(Data, Float)
        case boundary
    }
    private var pending = [Input]()
    private var leadIn = [(Data, Float)]()
    private var blocked: Bool
    private var activity = SpeechPause()
    private var finishing = false
    private var limitReached = false
    private var draft = ""
    private var draining = false
    private var closed = false
    private var waitingSamples = 0
    // Only the queue head may feed the decoder. Stop reviewing as soon as a real phrase starts.
    var review: (([String: Any]) -> Void)?
    private var inputKey = ""
    private var reviewing = false

    init(blocked: Bool = false, report: @escaping (DictationEvent) -> Void, open: @escaping Open) {
        self.blocked = blocked
        self.report = report
        self.open = open
    }

    func ready(inputKey: String) {
        guard !closed, !draining else { return }
        self.inputKey = inputKey
        report(.ready)
    }

    func activate() {
        blocked = false
        replay()
    }

    private func startPhrase() {
        let id = UUID()
        phraseID = id
        phrase = open(inputKey) { [weak self] event in
            guard let self, self.phraseID == id else { return }
            self.receive(event)
        }
        guard phrase != nil else {
            fail("本机识别不可用，请改用文字输入。")
            return
        }
        watchPhrase(id, after: Self.limitSeconds)
    }

    // The wall clock cannot measure speech. Allow delayed microphone callbacks to
    // catch up, and only diagnose a stalled recording if its PCM clock has stopped.
    private func watchPhrase(_ id: UUID, after seconds: Int) {
        let samples = pause.samples
        DispatchQueue.main.asyncAfter(deadline: .now() + .seconds(seconds)) { [weak self] in
            guard let self, self.phraseID == id, !self.finishing else { return }
            if self.pause.samples == samples {
                self.fail("本机听写中断，请检查麦克风和语音组件后重新开麦。", draft: self.draft)
            } else {
                self.watchPhrase(id, after: Self.timeoutSeconds)
            }
        }
    }

    func append(_ data: Data, level: Float, capturedAt: TimeInterval? = nil) {
        guard !closed, !draining else { return }
        // A reopened mic must report speech on its own clock even when recognition is queued.
        // Never replay activity notifications from stored PCM.
        if !activity.heardSpeech {
            _ = activity.accept(samples: data.count / 2, rms: level, minimumOnset: Self.minimumOnset)
            report(.activity(capturedAt, audible: activity.audible, confirmed: activity.heardSpeech))
            guard !closed else { return }
        }
        if blocked || finishing {
            enqueue(.audio(data, level))
            if finishing && !closed {
                waitingSamples += data.count / 2
                if waitingSamples >= Self.timeoutSeconds * 16000 { skip("未收到最终转写，本句未发送。") }
            }
            return
        }
        process(data, level: level)
    }

    private func enqueue(_ input: Input) {
        // At 100 ms/chunk this bounds each waiting capture to 30 s (under 1 MiB of PCM).
        guard pending.count < 300 else {
            fail("录音积压过多，已停止本次收音。未完成的部分请重新说一次。")
            return
        }
        pending.append(input)
    }

    private func process(_ data: Data, level: Float) {
        let previousQuiet = pause.quiet
        let shouldFinish = pause.accept(samples: data.count / 2, rms: level, minimumOnset: Self.minimumOnset)
        if phrase == nil {
            leadIn.append((data, level))
            if leadIn.count > 5 { leadIn.removeFirst() }
            guard pause.heardSpeech else {
                if let review {
                    reviewing = true
                    review(["pcm": data.base64EncodedString(), "inputKey": inputKey, "level": level,
                            "gate": max(pause.threshold, Self.minimumOnset)])
                }
                return
            }
            startBufferedPhrase()
            return
        }
        let quiet = pause.quiet
        let shortPause = pause.heardSpeech && !shouldFinish && [3200, 6400].contains {
            previousQuiet < $0 && quiet >= $0
        }
        // Keep 200 ms of tail. Room noise beyond it can look like another speaker
        // to the decoder. Preserve the sample clock and resume on the first syllable.
        let muteBackground = pause.heardSpeech && previousQuiet >= 3200 && pause.belowFloor
        let pcm = muteBackground ? Data(count: data.count) : data
        do { try phrase?.append(pcm, pause: shortPause) } catch {
            fail("无法处理麦克风音频。")
            return
        }
        // A natural end exactly at the limit is a complete sentence. Otherwise
        // flush the last frame for review without submitting a truncated command.
        if !shouldFinish && pause.samples >= Self.limitSeconds * 16000 {
            limitReached = true
            finishPhrase()
            return
        }
        // The phrase clock is reset before replaying pre-roll, so it also covers
        // partial taps and matches the sample count received by the decoder.
        if pause.heardSpeech {
            if previousQuiet >= 3200 && quiet == 0 {
                report(.pause(0, endSample: pause.samples))
            } else if shortPause || shouldFinish {
                report(.pause(quiet / 16, endSample: pause.samples))
            }
        }
        if shouldFinish { finishPhrase() }
    }

    func finish() {
        guard !closed, !draining else { return }
        if blocked || finishing {
            if case .audio = pending.last { enqueue(.boundary) }
            return
        }
        finishPhrase()
    }

    func drain() {
        guard !closed, !draining else { return }
        draining = true
        replay()
    }

    private var hasAudio: Bool {
        phrase != nil || leadIn.contains { $0.1 >= max(pause.threshold, Self.minimumOnset) }
    }

    private func finishPhrase() {
        if phrase == nil && hasAudio {
            startBufferedPhrase()
            guard !closed, !finishing else { return }
        }
        guard let phrase, let id = phraseID else {
            leadIn.removeAll()
            complete(.transcript("", final: true))
            return
        }
        finishing = true
        waitingSamples = 0
        report(.finishing)
        phrase.finish()
        DispatchQueue.main.asyncAfter(deadline: .now() + .seconds(Self.timeoutSeconds)) { [weak self] in
            guard let self, self.phraseID == id else { return }
            self.skip("未收到最终转写，本句未发送。")
        }
    }

    private func receive(_ event: DictationEvent) {
        switch event {
        case .transcript(let text, let final, _, let reset):
            if reset { draft = "" }
            if text.contains(where: { $0.isLetter || $0.isNumber || $0.isSymbol }) { draft = text }
            if limitReached {
                guard final else { return }
                if draft.isEmpty {
                    // Sustained background noise can open the level detector indefinitely.
                    // End this capture so it cannot immediately trigger another empty phrase.
                    cancel()
                    report(.drained(limitReached: true))
                } else {
                    fail("录音已达一分钟，请核对转写后再发送。", draft: draft)
                }
                return
            }
            if final {
                if text.isEmpty { complete(.skipped("没有听清，请再说一次。")) }
                else { complete(event) }
                return
            }
            let previousQuiet = pause.quiet
            pause.notePartial(text)
            if previousQuiet >= 3200 && pause.quiet == 0 { report(.pause(0, endSample: pause.samples)) }
            report(event)
        case .turnEnd:
            draft = ""
            report(event)
        case .progress(_, let reset):
            if reset { draft = "" }
            if !limitReached { report(event) }
        case .skipped(let message, _):
            if limitReached { fail(message) }
            else { complete(event) }
        case .failure(let message, _, _): skip(message)
        default: report(event)
        }
    }

    private func skip(_ message: String) {
        if limitReached { return fail(message, draft: draft) }
        phraseID = nil
        phrase?.cancel()
        complete(.skipped(message))
    }

    private func complete(_ event: DictationEvent) {
        phraseID = nil
        phrase = nil
        finishing = false
        limitReached = false
        draft = ""
        pause.reset()
        activity = pause
        report(event)
        replay()
    }

    private func startBufferedPhrase() {
        cancelReview()
        let buffered = leadIn
        leadIn.removeAll()
        pause.reset()
        startPhrase()
        for (data, level) in buffered where !closed { process(data, level: level) }
    }

    private var replaying = false

    private func replay() {
        guard !blocked, !closed, !replaying else { return }
        replaying = true
        defer { replaying = false }
        while !finishing && !closed && !pending.isEmpty {
            switch pending.removeFirst() {
            case .audio(let data, let level): process(data, level: level)
            case .boundary:
                if hasAudio { finishPhrase() }
                else {
                    leadIn.removeAll()
                    pause.reset()
                }
            }
        }
        guard draining, !finishing, !closed else { return }
        if hasAudio { finishPhrase() }
        guard !finishing, !closed else { return }
        if reviewing, let review {
            // Keep the capture routable until its final local draft has crossed the pipe.
            review(["final": true])
            DispatchQueue.main.asyncAfter(deadline: .now() + 4) { [weak self] in
                guard let self, self.reviewing else { return }
                self.fail("未收到最终转写，本句未发送。")
            }
        } else {
            reviewDone()
        }
    }

    func reviewDone() {
        guard !closed, draining else { return }
        review = nil
        reviewing = false
        closed = true
        report(.drained(limitReached: false))
    }

    func cancelReviewUnlessDraining() {
        if !draining { cancelReview() }
    }

    func cancelReview() {
        if reviewing { review?(["cancel": true]) }
        review = nil
        reviewing = false
    }

    func fail(_ message: String, draft: String? = nil) {
        guard !closed else { return }
        cancel()
        report(.failure(message, draft: draft, limitReached: limitReached))
    }

    func cancel() {
        cancelReview()
        closed = true
        phraseID = nil
        phrase?.cancel()
        phrase = nil
        leadIn.removeAll()
        pending.removeAll()
    }
}
