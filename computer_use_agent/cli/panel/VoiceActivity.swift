// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AVFoundation
import Speech

enum VoiceEvent { case speech, unavailable }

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
            // Current Apple runtimes may only deliver errors on detector.results. Use the first
            // nonempty, VAD-gated dictation result as activity, never as the instruction.
            let events = Task {
                do {
                    for try await event in detector.results where event.speechDetected {
                        if !Task.isCancelled { report(.speech) }
                        return
                    }
                } catch { if !Task.isCancelled { report(.unavailable) } }
            }
            defer { events.cancel() }
            do {
                try await analyzer.prepareToAnalyze(in: format)
                try Task.checkCancellation()
                try await analyzer.start(inputSequence: stream)
                for try await result in dictation.results where !result.text.characters.isEmpty {
                    if !Task.isCancelled { report(.speech) }
                    await analyzer.cancelAndFinishNow()
                    return
                }
                if !Task.isCancelled { report(.unavailable) }
            } catch {
                await analyzer.cancelAndFinishNow()
                throw error
            }
            await analyzer.cancelAndFinishNow()
        }
    }
#endif

/// One monitor interval. A late callback must never interrupt a different turn.
@MainActor final class SpeechOnset {
    private var active = true
    private var waitForSilence: Bool
    private var detector: VoiceDetector?
    private var recent = Data()
    private let trimLeadIn: Bool
    private var quietSamples = 0
    private var energy = RealtimePause()
    var samples: Int { energy.samples }
    private let notify: (Data) -> Void

    init(afterSpeech: Bool, trimLeadIn: Bool, makeDetector: VoiceDetectorFactory, notify: @escaping (Data) -> Void) {
        self.notify = notify
        self.trimLeadIn = trimLeadIn
        waitForSilence = afterSpeech
        detector = makeDetector { [weak self] event in self?.receive(event) }
    }

    func accept(_ data: Data, level: Float) {
        guard active else { return }
        _ = energy.accept(samples: data.count / 2, rms: level, automatic: false)
        if waitForSilence {
            if energy.endedInSilence {
                waitForSilence = false
                energy = RealtimePause()
            }
            return
        }
        // Trim only the upload copy. The detector must receive the uninterrupted
        // signal, including low-level speech. Keep 100 ms before the new sound.
        if trimLeadIn {
            if level < 0.001 {
                quietSamples += data.count / 2
            } else {
                if quietSamples >= 19200 { recent = Data(recent.suffix(3200)) }
                quietSamples = 0
            }
        }
        recent.append(data)
        // Native callbacks lag the audio. Bound the in-memory pre-roll to three seconds.
        let limit = detector == nil ? 9600 : 96000
        if recent.count > limit { recent.removeFirst(recent.count - limit) }
        if let detector { detector.append(data) } else if energy.sustained { trigger() }
    }

    private func receive(_ event: VoiceEvent) {
        guard active, let current = detector else { return }
        switch event {
        case .speech: if !recent.isEmpty { trigger() }
        case .unavailable:
            detector = nil
            current.stop()
            recent = Data(recent.suffix(9600))
            if energy.sustained { trigger() }
        }
    }

    private func trigger() {
        let audio = recent
        stop()
        notify(audio)
    }

    func stop() {
        active = false
        detector?.stop()
        detector = nil
        recent = Data()
    }
}
