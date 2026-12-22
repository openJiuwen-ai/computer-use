// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AVFoundation
import Speech

/// One user-initiated session. The microphone, including its permission prompt,
/// belongs to the same lifetime as the speech request.
@MainActor final class LocalDictation: PanelDictation {
    typealias Authorization = @Sendable (SFSpeechRecognizerAuthorizationStatus) -> Void
    private let microphone: Microphone
    private let requestAccess: (@escaping Authorization) -> Void
    private var session: UUID?
    private var recognizer: SFSpeechRecognizer?
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var task: SFSpeechRecognitionTask?
    private var report: ((DictationEvent) -> Void)?

    init(
        microphone: Microphone,
        requestAccess: @escaping (@escaping Authorization) -> Void = { SFSpeechRecognizer.requestAuthorization($0) }
    ) {
        self.microphone = microphone
        self.requestAccess = requestAccess
    }

    func begin(_ report: @escaping (DictationEvent) -> Void) {
        let id = UUID()
        session = id
        self.report = report
        requestAccess { [weak self] status in
            DispatchQueue.main.async { [weak self] in
                guard let self, self.session == id else { return }
                guard status == .authorized else {
                    report(.failure("请在系统设置的“隐私与安全性”中允许语音识别，或改用文字输入。"))
                    return
                }
                self.openMicrophone(id)
            }
        }
    }

    private func openMicrophone(_ id: UUID) {
        guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "zh-CN")), recognizer.isAvailable,
            recognizer.supportsOnDeviceRecognition
        else {
            report?(.failure("本机普通话识别不可用。可在输入框使用系统听写或键入指令。"))
            return
        }
        self.recognizer = recognizer
        microphone.start(
            onChunk: { [weak self] data, _ in self?.append(data) },
            onError: { [weak self] message in self?.report?(.failure(message)) },
            onReady: { [weak self] in self?.recognize(id, with: recognizer) })
    }

    private func recognize(_ id: UUID, with recognizer: SFSpeechRecognizer) {
        // Microphone permission may have taken time. Never fall back to network recognition.
        guard recognizer.isAvailable && recognizer.supportsOnDeviceRecognition else {
            report?(.failure("本机识别不可用，请改用文字输入。"))
            return
        }
        let input = SFSpeechAudioBufferRecognitionRequest()
        input.requiresOnDeviceRecognition = true
        input.shouldReportPartialResults = true
        request = input
        task = recognizer.recognitionTask(with: input) { [weak self] result, error in
            DispatchQueue.main.async { [weak self] in
                guard let self, self.session == id else { return }
                if let result, error == nil {
                    self.report?(.transcript(result.bestTranscription.formattedString, final: result.isFinal))
                } else {
                    self.report?(.failure("本机识别未完成。请核对输入框中的文字或使用系统听写。"))
                }
            }
        }
        report?(.ready)
        DispatchQueue.main.asyncAfter(deadline: .now() + 60) { [weak self] in
            guard let self, self.session == id, self.request != nil else { return }
            self.report?(.failure("已达到一分钟录音上限，请核对转写后再发送。"))
        }
    }

    private func append(_ data: Data) {
        guard let request else { return }
        let frames = AVAudioFrameCount(data.count / MemoryLayout<Int16>.size)
        guard let format = MicrophonePCM.format,
            let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frames),
            let samples = buffer.int16ChannelData?[0]
        else {
            report?(.failure("无法处理麦克风音频。"))
            return
        }
        buffer.frameLength = frames
        data.copyBytes(to: UnsafeMutableRawBufferPointer(start: samples, count: data.count))
        request.append(buffer)
    }

    func finish() {
        microphone.stop()  // Drain any final short PCM chunk before endAudio().
        guard let id = session else { return }
        request?.endAudio()
        request = nil
        DispatchQueue.main.asyncAfter(deadline: .now() + 4) { [weak self] in
            guard let self, self.session == id else { return }
            self.report?(.failure("未收到最终转写，请核对文字后再发送。"))
        }
    }

    func cancel() {
        session = nil
        report = nil
        request?.endAudio()
        request = nil
        task?.cancel()
        task = nil
        recognizer = nil
        microphone.stop()
    }
}
