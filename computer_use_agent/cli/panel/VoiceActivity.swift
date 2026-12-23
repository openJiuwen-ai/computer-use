// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AVFoundation
import Speech

enum VoiceEvent {
    case speech(through: Int)
    case silence(from: Int, through: Int)
    case unavailable
}

@MainActor protocol VoiceDetector: AnyObject {
    func append(_ data: Data)
    func stop()
}

typealias VoiceDetectorFactory = @MainActor (@escaping @MainActor (VoiceEvent) -> Void) -> VoiceDetector?

@MainActor func systemVoiceDetector(report: @escaping @MainActor (VoiceEvent) -> Void) -> VoiceDetector? {
    #if compiler(>=6.2)
        if #available(macOS 26, *) { return AppleVoiceDetector(report: report) }
    #endif
    return nil
}

#if compiler(>=6.2)
    @available(macOS 26, *) @MainActor private final class AppleVoiceDetector: VoiceDetector {
        private let input = AsyncStream<AnalyzerInput>.makeStream(bufferingPolicy: .bufferingOldest(30))
        private var analysis: Task<Void, Never>?
        private let report: @MainActor (VoiceEvent) -> Void

        init(report: @escaping @MainActor (VoiceEvent) -> Void) {
            self.report = report
            let stream = input.stream
            analysis = Task {
                do { try await Self.analyze(stream, report: report) } catch {
                    if !Task.isCancelled { report(.unavailable) }
                }
            }
        }

        func append(_ data: Data) {
            let frames = AVAudioFrameCount(data.count / MemoryLayout<Int16>.size)
            guard let format = MicrophonePCM.format,
                let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames),
                let samples = buffer.int16ChannelData?[0]
            else { return report(.unavailable) }
            buffer.frameLength = frames
            data.copyBytes(to: UnsafeMutableRawBufferPointer(start: samples, count: data.count))
            if case .dropped = input.continuation.yield(AnalyzerInput(buffer: buffer)) { report(.unavailable) }
        }

        func stop() {
            analysis?.cancel()
            input.continuation.finish()
            analysis = nil
        }

        private static func analyze(
            _ stream: AsyncStream<AnalyzerInput>, report: @escaping @MainActor (VoiceEvent) -> Void
        ) async throws {
            // SpeechDetector cannot run alone. Never install language assets on opening the mic.
            let locales = await DictationTranscriber.installedLocales
            try Task.checkCancellation()
            guard
                let locale = locales.first(where: { $0.identifier == "zh_CN" })
                    ?? locales.first(where: { $0.language.languageCode?.identifier == "zh" }),
                let format = MicrophonePCM.format
            else { return report(.unavailable) }
            let detector = SpeechDetector(detectionOptions: .init(sensitivityLevel: .medium), reportResults: true)
            let dictation = DictationTranscriber(locale: locale, preset: .progressiveLongDictation)
            let analyzer = SpeechAnalyzer(modules: [detector, dictation])
            // Some systems emit only errors on detector.results. The companion transcriber
            // then supplies time ranges for speech activity without retaining any words.
            let events = Task {
                do {
                    for try await event in detector.results {
                        guard !Task.isCancelled else { return }
                        let start = sampleOffset(event.range.start)
                        let end = sampleOffset(event.range.end)
                        if event.speechDetected {
                            report(.speech(through: end))
                        } else {
                            report(.silence(from: start, through: end))
                        }
                    }
                } catch { if !Task.isCancelled { report(.unavailable) } }
            }
            defer { events.cancel() }
            do {
                try await analyzer.prepareToAnalyze(in: format)
                try Task.checkCancellation()
                try await analyzer.start(inputSequence: stream)
                for try await result in dictation.results where !result.text.characters.isEmpty {
                    guard !Task.isCancelled else { break }
                    report(.speech(through: sampleOffset(result.range.end)))
                }
                if !Task.isCancelled { report(.unavailable) }
            } catch {
                await analyzer.cancelAndFinishNow()
                throw error
            }
            await analyzer.cancelAndFinishNow()
        }

        private static func sampleOffset(_ time: CMTime) -> Int {
            guard time.isNumeric else { return 0 }
            return max(0, Int(time.convertScale(16000, method: .roundHalfAwayFromZero).value))
        }
    }
#endif

/// One phrase from pre-roll through the end of speech. Each detector owns a separate PCM timeline.
@MainActor final class SpeechInterval {
    private var active = true
    private var waitForSilence: Bool
    private var detector: VoiceDetector?
    private var recent = Data()
    private let trimLeadIn: Bool
    private var quietSamples = 0
    private var pause: SpeechPause
    private var uploadedSamples = 0
    private var lastVoice = 0
    private var silence: Range<Int>?
    private let notify: (Data) -> Void
    var onPause: (() -> Void)?

    init(
        afterSpeech: Bool, trimLeadIn: Bool, makeDetector: VoiceDetectorFactory, pause: SpeechPause = SpeechPause(),
        notify: @escaping (Data) -> Void
    ) {
        self.notify = notify
        self.trimLeadIn = trimLeadIn
        self.pause = pause
        waitForSilence = afterSpeech
        detector = makeDetector { [weak self] event in self?.receive(event) }
    }

    var samples: Int { pause.samples }
    var endedInSilence: Bool { pause.quiet >= 1600 || nativePause }

    var nextPause: SpeechPause {
        var next = pause
        next.reset()
        return next
    }

    // A single transition or finalized transcript fragment isn't an utterance boundary.
    // Require a full non-speech interval and ignore results delayed past a possible new word.
    private var nativePause: Bool {
        guard let silence, samples - silence.upperBound <= 1600 else { return false }
        return silence.upperBound - max(lastVoice, silence.lowerBound) >= SpeechPause.pauseSamples
    }

    func shouldSubmit(automatic: Bool) -> Bool {
        guard active, uploadedSamples > 0 else { return false }
        if uploadedSamples >= 60 * 16000 { return true }
        guard automatic else { return false }
        let quiet = min(pause.quiet, samples - lastVoice)
        return quiet >= SpeechPause.pauseSamples
    }

    func accept(_ data: Data, level: Float) {
        guard active else { return }
        let count = data.count / 2
        _ = pause.accept(samples: count, rms: level, nativeActivity: detector != nil && lastVoice > 0)
        if waitForSilence {
            if endedInSilence {
                waitForSilence = false
                pause.reset()
            }
            return
        }
        if uploadedSamples > 0 {
            uploadedSamples += count
            detector?.append(data)
            return
        }
        // Trim only the upload copy. The detector must receive the uninterrupted
        // signal, including low-level speech. Keep 100 ms before the new sound.
        if trimLeadIn {
            if level < 0.001 {
                quietSamples += count
            } else {
                if quietSamples >= SpeechPause.pauseSamples { recent = Data(recent.suffix(3200)) }
                quietSamples = 0
            }
        }
        recent.append(data)
        let limit = detector == nil ? 9600 : 96000
        if recent.count > limit { recent.removeFirst(recent.count - limit) }
        if let detector { detector.append(data) } else if pause.sustainedVoice { trigger() }
    }

    private func receive(_ event: VoiceEvent) {
        guard active, let current = detector else { return }
        switch event {
        case .speech(let end):
            guard end > lastVoice || uploadedSamples == 0 else { return }
            lastVoice = end > 0 ? min(samples, end) : samples
            if uploadedSamples == 0 && !recent.isEmpty { trigger() }
        case .silence(let start, let end):
            let through = min(samples, end)
            guard through > max(lastVoice, start), through > (silence?.upperBound ?? 0) else { return }
            if let previous = silence, previous.upperBound >= start {
                silence = previous.lowerBound..<through
            } else {
                silence = start..<through
            }
            if uploadedSamples > 0 && nativePause { onPause?() }
        case .unavailable:
            detector = nil
            current.stop()
            silence = nil
            guard uploadedSamples == 0 else { return }
            recent = Data(recent.suffix(9600))
            if pause.sustainedVoice { trigger() }
        }
    }

    private func trigger() {
        let audio = recent
        recent = Data()
        uploadedSamples = audio.count / 2
        notify(audio)
    }

    func stop() {
        active = false
        detector?.stop()
        detector = nil
        recent = Data()
    }
}
