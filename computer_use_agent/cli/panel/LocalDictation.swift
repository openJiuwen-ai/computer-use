// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AVFoundation
import Speech

/// A microphone session spans many short-lived, strictly on-device recognition tasks.
@MainActor final class LocalDictation: PanelDictation {
    typealias Authorization = @Sendable (SFSpeechRecognizerAuthorizationStatus) -> Void
    private let microphone: PanelMicrophone
    private let requestAccess: (@escaping Authorization) -> Void
    private var session: UUID?
    private var stream: DictationStream?

    init(
        microphone: PanelMicrophone,
        requestAccess: @escaping (@escaping Authorization) -> Void = { SFSpeechRecognizer.requestAuthorization($0) }
    ) {
        self.microphone = microphone
        self.requestAccess = requestAccess
    }

    func begin(continuous: Bool, _ report: @escaping (DictationEvent) -> Void) {
        let id = UUID()
        session = id
        requestAccess { [weak self] status in
            DispatchQueue.main.async { [weak self] in
                guard let self, self.session == id else { return }
                guard status == .authorized else {
                    report(.failure("请在系统设置的“隐私与安全性”中允许语音识别，或改用文字输入。"))
                    return
                }
                self.openMicrophone(continuous: continuous, report)
            }
        }
    }

    private func openMicrophone(continuous: Bool, _ report: @escaping (DictationEvent) -> Void) {
        guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "zh-CN")), recognizer.isAvailable,
            recognizer.supportsOnDeviceRecognition
        else {
            report(.failure("本机普通话识别不可用。可在输入框使用系统听写或键入指令。"))
            return
        }
        let stream = DictationStream(continuous: continuous, report: report) { callback in
            guard recognizer.isAvailable, recognizer.supportsOnDeviceRecognition else { return nil }
            return OnDevicePhrase(recognizer, callback)
        }
        self.stream = stream
        microphone.start(
            onChunk: { [weak self, weak stream] data, level in
                stream?.append(data, level: level, capturedAt: self?.microphone.capturedAt)
            }, onError: { report(.failure($0)) }, onReady: { [weak stream] in stream?.ready() })
    }

    func flushAvailable() { microphone.flushAvailable() }

    func finish() {
        // Include already captured tail audio when the user presses Send mid-chunk.
        if stream?.continuous == true { microphone.flushAvailable() } else { microphone.stop() }
        stream?.finish()
    }

    func cancel() {
        session = nil
        stream?.cancel()
        stream = nil
        microphone.stop()
    }
}

@MainActor protocol SpeechPhrase {
    func append(_ data: Data) throws
    func finish()
    func cancel()
}

@MainActor private final class OnDevicePhrase: SpeechPhrase {
    private let request = SFSpeechAudioBufferRecognitionRequest()
    private let task: SFSpeechRecognitionTask

    init(_ recognizer: SFSpeechRecognizer, _ report: @escaping (DictationEvent) -> Void) {
        request.requiresOnDeviceRecognition = true
        request.shouldReportPartialResults = true
        task = recognizer.recognitionTask(with: request) { result, error in
            DispatchQueue.main.async {
                if let result, error == nil {
                    report(.transcript(result.bestTranscription.formattedString, final: result.isFinal))
                } else {
                    report(.failure("本机识别未完成。请核对输入框中的文字或使用系统听写。"))
                }
            }
        }
    }

    func append(_ data: Data) throws {
        let frames = AVAudioFrameCount(data.count / MemoryLayout<Int16>.size)
        guard let format = MicrophonePCM.format,
            let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames),
            let samples = buffer.int16ChannelData?[0]
        else { throw MicrophonePCM.Failure.conversion }
        buffer.frameLength = frames
        data.copyBytes(to: UnsafeMutableRawBufferPointer(start: samples, count: data.count))
        request.append(buffer)
    }

    func finish() { request.endAudio() }
    func cancel() { task.cancel() }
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
    private(set) var quiet = 0
    private(set) var samples = 0
    private(set) var heardSpeech = false
    var sustainedVoice: Bool { voiced >= 3200 }
    var atLimit: Bool { samples >= 60 * 16000 }

    // Compare the tail with two adjacent speech chunks, not a single loud tap.
    // Cap the adjustment so a loud start does not mask softer words.
    var threshold: Float { threshold(nativeActivity: false) }

    private func threshold(nativeActivity: Bool) -> Float {
        // Native time ranges protect soft continuations independently of volume. Allow
        // a smaller drop from the speaker's level in this case, with the same noise cap.
        let ratio: Float = nativeActivity ? 0.4 : 0.25
        return max(floor, min(0.03, sustained * ratio))
    }

    mutating func accept(samples count: Int, rms: Float, nativeActivity: Bool = false) -> Bool {
        samples += count
        if rms >= threshold(nativeActivity: nativeActivity) {
            voiced += count
            quiet = 0
            background = 0
            if sustainedVoice {
                heardSpeech = true
                sustained = max(sustained, min(previous, rms))
            }
        } else {
            quiet += count
            voiced = 0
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

/// Keep short leading audio, and queue the next words while Apple finalizes the previous phrase.
/// Only transcript events reach the panel. Audio stays in memory for the current session.
@MainActor final class DictationStream {
    typealias Open = (@escaping (DictationEvent) -> Void) -> SpeechPhrase?
    let continuous: Bool
    private let report: (DictationEvent) -> Void
    private let open: Open
    private var phrase: SpeechPhrase?
    private var phraseID: UUID?
    private var pause = SpeechPause()
    private var pending = [(Data, Float, TimeInterval?)]()
    private var recognized = ""
    private var finishing = false
    private var closed = false

    init(continuous: Bool, report: @escaping (DictationEvent) -> Void, open: @escaping Open) {
        self.continuous = continuous
        self.report = report
        self.open = open
    }

    func ready() {
        guard !closed else { return }
        if !continuous { startPhrase() }
        if !closed { report(.ready) }
    }

    private func startPhrase() {
        let id = UUID()
        phraseID = id
        phrase = open { [weak self] event in
            guard let self, self.phraseID == id else { return }
            self.receive(event)
        }
        guard phrase != nil else {
            fail("本机识别不可用，请改用文字输入。")
            return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 60) { [weak self] in
            guard let self, self.phraseID == id, !self.finishing else { return }
            self.fail("单句已达到一分钟上限，请核对转写后再发送。")
        }
    }

    func append(_ data: Data, level: Float, capturedAt: TimeInterval? = nil) {
        guard !closed else { return }
        if finishing {
            // 100 ms chunks, bounded by the same four seconds as the final-result timeout.
            pending.append((data, level, capturedAt))
            if pending.count >= 40 { skip("未收到最终转写，本句未发送。") }
            return
        }
        let audible = level >= pause.threshold
        let shouldFinish = pause.accept(samples: data.count / 2, rms: level) && continuous
        if continuous && phrase == nil && recognized.isEmpty {
            report(.activity(capturedAt, audible: audible, confirmed: pause.heardSpeech))
            guard !closed else { return }
        }
        if phrase == nil && !recognized.isEmpty {
            // Apple may finalize a fragment before the user's pause. Keep the same
            // voice turn until the PCM clock confirms a boundary.
            if audible { startPhrase() }
        } else if phrase == nil {
            // Don't run a recognizer in silence. Replay the lead-in once speech is confirmed.
            pending.append((data, level, capturedAt))
            if pending.count > 5 { pending.removeFirst() }
            guard pause.heardSpeech else { return }
            startBufferedPhrase()
            return
        }
        guard !pause.atLimit else {
            fail("单句已达到一分钟上限，请核对转写后再发送。")
            return
        }
        do { try phrase?.append(data) } catch {
            fail("无法处理麦克风音频。")
            return
        }
        if shouldFinish { finish() }
    }

    func finish() {
        guard !closed, !finishing else { return }
        if phrase == nil && pending.contains(where: { $0.1 >= pause.threshold }) {
            startBufferedPhrase()
            guard !closed, !finishing else { return }
        }
        guard let phrase, let id = phraseID else {
            pending.removeAll()
            complete(.transcript(recognized, final: true))
            return
        }
        finishing = true
        report(.finishing)
        phrase.finish()
        DispatchQueue.main.asyncAfter(deadline: .now() + 4) { [weak self] in
            guard let self, self.phraseID == id else { return }
            self.skip("未收到最终转写，本句未发送。")
        }
    }

    private func receive(_ event: DictationEvent) {
        switch event {
        case .transcript(let text, final: true) where continuous && !finishing && !text.isEmpty:
            phraseID = nil
            phrase = nil
            recognized += text
            report(.transcript(recognized, final: false))
        case .transcript(let text, final: true):
            complete(.transcript(text.isEmpty ? "" : recognized + text, final: true))
        case .transcript(let text, final: false):
            pause.notePartial(text)
            report(.transcript(recognized + text, final: false))
        case .failure(let message): skip(message)
        default: report(event)
        }
    }

    private func skip(_ message: String) {
        guard continuous else { return fail(message) }
        phraseID = nil
        phrase?.cancel()
        complete(.skipped("本句识别未完成，已跳过。请再说一次。"))
    }

    private func complete(_ event: DictationEvent) {
        phraseID = nil
        phrase = nil
        recognized = ""
        finishing = false
        pause.reset()
        report(event)
        if continuous { replay() }
    }

    private func startBufferedPhrase() {
        pause.reset()
        startPhrase()
        replay()
    }

    private func replay() {
        let buffered = pending
        pending.removeAll()
        for (data, level, time) in buffered { append(data, level: level, capturedAt: time) }
    }

    private func fail(_ message: String) {
        cancel()
        report(.failure(message))
    }

    func cancel() {
        closed = true
        phraseID = nil
        phrase?.cancel()
        phrase = nil
        pending.removeAll()
    }
}
