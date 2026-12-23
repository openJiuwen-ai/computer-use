// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import Combine

enum DictationEvent {
    case ready
    case finishing
    case transcript(String, final: Bool)
    case skipped(String)
    case failure(String)
}

@MainActor protocol PanelMicrophone {
    func start(
        onChunk: @escaping (Data, Float) -> Void, onError: @escaping (String) -> Void, onReady: @escaping () -> Void)
    func flushAvailable()
    func stop()
}

extension Microphone: PanelMicrophone {}

@MainActor protocol PanelDictation {
    func begin(continuous: Bool, _ report: @escaping (DictationEvent) -> Void)
    func finish()
    func cancel()
}

/// Base64 may consist entirely of slashes. Avoid doubling a buffered audio frame on the wire.
func panelFrame(_ event: [String: Any]) -> Data? {
    guard let data = try? JSONSerialization.data(withJSONObject: event, options: .withoutEscapingSlashes),
        data.count < 65536
    else { return nil }
    return data
}

/// Use the PCM clock, independent of window reads and UI animation.
struct RealtimePause {
    enum Decision { case listen, submit, discard }
    private var voiced = 0
    private var quiet = 0
    private(set) var samples = 0
    private(set) var heardSpeech = false
    var endedInSilence: Bool { quiet >= 1600 }
    var sustained: Bool { voiced >= 3200 }

    init(detectedSpeechSamples: Int = 0) {
        samples = detectedSpeechSamples
        heardSpeech = detectedSpeechSamples > 0
    }

    mutating func accept(samples count: Int, rms: Float, automatic: Bool) -> Decision {
        samples += count
        if rms >= 0.01 {
            voiced += count
            quiet = 0
            if sustained { heardSpeech = true }
        } else {
            quiet += count
            voiced = 0
        }
        if automatic && !heardSpeech && samples >= 12 * 16000 { return .discard }
        if automatic && heardSpeech && quiet >= 19200 { return .submit }
        return samples >= 60 * 16000 ? .submit : .listen
    }
}

struct SharedWindow {
    let app: String
    let title: String
}

@MainActor final class PanelState: ObservableObject {
    enum Phase: String {
        case idle = "就绪"
        case connecting = "连接中"
        case sending = "正在发送"
        case thinking = "思考中"
        case checking = "核对中"
        case responding = "回复中"
        case permission = "正在打开麦克风"
        case awaitingSpeech = "等待人声"
        case listening = "正在听"
        case submitting = "转写中"
        case executing = "操作中"
        case stopping = "停止中"
    }

    @Published private(set) var phase = Phase.idle
    @Published private(set) var draft = ""
    @Published private(set) var question = ""
    @Published private(set) var reply = ""
    @Published private(set) var notice = ""

    @Published var settings = false
    @Published var picker = false
    @Published var confirm = false
    @Published private(set) var configured = false
    @Published private(set) var summary = ""
    @Published var target: SharedWindow?
    @Published var execute = false
    @Published var globalInput = false
    @Published private(set) var choices: [String] = []
    @Published private(set) var catalogApp = ""
    @Published private(set) var loading = false
    @Published private(set) var catalogError = ""
    private var token = ""
    private var voice = false
    private var pause = RealtimePause()
    enum Monitor { case off, opening, armed, speaking }
    @Published private(set) var monitor = Monitor.off
    private var onset: SpeechOnset?
    var makeVoiceDetector: VoiceDetectorFactory = systemVoiceDetector
    private var captureID: UUID?
    var hearingFollowup: Bool { monitor == .speaking }
    private var microphone: PanelMicrophone?
    private var sendMedia: (([String: Any]) -> Void)?
    var realtime: Bool { sendMedia != nil }

    private let send: ([String: String]) -> Void
    private let dictation: PanelDictation
    @Published var automatic = true
    @Published private(set) var remotePhase = Phase.idle
    private var session: UUID?
    private var prefix = ""
    private var sendAfterDictation = false
    private var continuous = false

    init(dictation: PanelDictation, send: @escaping ([String: String]) -> Void) {
        self.dictation = dictation
        self.send = send
    }

    convenience init(microphone: PanelMicrophone, send: @escaping ([String: Any]) -> Void) {
        self.init(dictation: LocalDictation(microphone: microphone)) { send($0) }
        self.microphone = microphone
        self.sendMedia = send
    }

    static func resultHeight(_ question: String) -> CGFloat { question.isEmpty ? 0 : 84 }
    static func panelHeight(_ result: CGFloat) -> CGFloat { 238 + (result > 0 ? result + 13 : 0) }
    var resultHeight: CGFloat { Self.resultHeight(question) }
    var busy: Bool { phase != .idle }
    var canMonitor: Bool {
        realtime && !hearingFollowup && [.sending, .thinking, .executing, .checking, .responding].contains(phase)
    }
    var dictating: Bool { session != nil }
    var canManageResult: Bool { realtime ? !busy : remotePhase == .idle }
    var canStart: Bool { realtime ? configured && !busy && !loading : !dictating }
    var hasText: Bool { !draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    func clearResult() {
        guard canManageResult else { return }
        summary = ""
        question = ""
        reply = ""
        notice = ""
    }

    func receive(_ event: [String: Any]) {
        if realtime {
            receiveMedia(event)
            return
        }
        guard event["type"] as? String == "status", let running = event["busy"] as? Bool,
            let text = event["text"] as? String
        else { return }
        if question.isEmpty { question = "实时桌面" }
        reply = text
        if remotePhase == .stopping && running { return }
        remotePhase = running ? .executing : .idle
        if !dictating { phase = remotePhase }
    }

    func cancel() {
        if realtime {
            cancelMedia()
            return
        }
        interrupt()
        if dictating {
            endDictation()
            draft = prefix
        }
    }
}

// The controller owns the desktop job. A status update must never finish local
// dictation, nor should a late recognition result replace a new correction.
extension PanelState {
    func interrupt() {
        if realtime {
            cancelMedia()
            return
        }
        guard remotePhase == .executing else { return }
        remotePhase = .stopping
        if !dictating { phase = .stopping }
        send(["type": "stop"])
    }

    func editDraft(_ text: String) {
        guard text != draft else { return }
        interrupt()
        if dictating { endDictation() }
        notice = ""
        draft = text
    }

    func submit() {
        guard canStart && hasText else { return }
        if realtime {
            start(voice: false)
            return
        }
        sendDraft()
    }

    private func sendDraft() {
        let event = ["type": "text", "text": draft]
        guard panelFrame(event) != nil else {
            if question.isEmpty { question = "未发送" }
            notice = "内容过长，请缩短任务后重试。"
            if dictating { endDictation() }
            return
        }
        question = draft
        draft = ""
        prefix = ""
        reply = ""
        notice = ""
        remotePhase = .executing
        if !dictating { phase = .executing }
        send(event)
    }

    func startDictation() {
        if realtime {
            start(voice: true)
            return
        }
        guard canStart else { return }
        continuous = automatic
        if !continuous { interrupt() }
        notice = ""
        prefix = draft
        sendAfterDictation = continuous
        let id = UUID()
        session = id
        phase = .permission
        dictation.begin(continuous: continuous) { [weak self] event in
            guard let self, self.session == id else { return }
            self.acceptDictation(event)
        }
    }

    func finishDictation(sendText: Bool) {
        guard dictating else { return }
        if continuous && !sendText {
            // Closing the mic preserves visible text and leaves any desktop job alone.
            endDictation()
            return
        }
        guard phase == .listening else { return }
        sendAfterDictation = sendText
        phase = .submitting
        dictation.finish()
    }

    private func endDictation() {
        session = nil
        phase = remotePhase
        dictation.cancel()
    }

    private func acceptDictation(_ event: DictationEvent) {
        switch event {
        case .ready: phase = .listening
        case .finishing: phase = .submitting
        case .transcript(let text, let final):
            let words = text.trimmingCharacters(in: .whitespacesAndNewlines)
            if !words.isEmpty {
                // Waiting for speech must never interrupt the running desktop job.
                if continuous && !final && draft == prefix { interrupt() }
                draft = prefix + (prefix.isEmpty ? "" : " ") + words
            }
            if final { completeDictation(hasWords: !words.isEmpty) }
        case .skipped(let message):
            draft = prefix
            phase = .listening
            showVoiceError(message)
        case .failure(let message):
            endDictation()
            showVoiceError(message)
        }
    }

    private func completeDictation(hasWords: Bool) {
        if continuous {
            phase = .listening
            if !hasWords {
                if draft != prefix { showVoiceError("未识别到完整指令，本句未发送。请再说一次。") }
                draft = prefix
                return
            }
        } else {
            endDictation()
            guard sendAfterDictation else { return }
        }
        if hasWords { sendDraft() } else { showVoiceError("未识别到完整指令，请检查文字后再发送。") }
    }

    private func showVoiceError(_ message: String) {
        if question.isEmpty { question = "语音输入" }
        notice = message
    }
}

// Realtime is selected at launch. Only this mode accepts audio and window-sharing events.
extension PanelState {
    func list(_ app: String = "") {
        guard realtime && !busy else { return }
        catalogApp = app
        choices = []
        catalogError = ""
        loading = true
        sendMedia?(["action": "list", "app": app])
    }

    private func request(id: String, voice: Bool) -> [String: Any] {
        [
            "action": "start", "id": id, "kind": voice ? "voice" : "text", "text": voice ? "" : draft,
            "execute": execute, "globalInput": execute && globalInput, "app": target?.app ?? "",
            "window": target?.title ?? ""
        ]
    }

    func start(voice: Bool) {
        guard realtime && canStart && (voice || hasText) else { return }
        let id = UUID().uuidString
        let event = request(id: id, voice: voice)
        clearResult()
        // Bound the actual UTF-8 frame (including JSON escapes) to the Python reader limit.
        guard panelFrame(event) != nil else {
            question = "未发送"
            notice = "内容过长，请缩短任务后重试。"
            return
        }
        self.voice = voice
        token = id
        phase = .connecting
        question = voice ? "语音任务" : draft
        if !voice { draft = "" }
        pause = RealtimePause()
        sendMedia?(event)
    }

    func cancelMedia(_ message: String = "") {
        guard busy && phase != .stopping else { return }
        phase = .stopping
        notice = message
        closeMicrophone()
        sendMedia?(["action": "cancel", "id": token])
    }

    func finishVoice() {
        guard hearingFollowup || phase == .listening else { return }
        microphone?.flushAvailable()
        submitVoice()
    }

    private func submitVoice() {
        if hearingFollowup {
            sendMedia?(["action": "speech_finish", "id": token])
        } else {
            guard phase == .listening else { return }
            phase = .sending
            sendMedia?(["action": "finish", "id": token])
        }
        armMonitor(afterSpeech: !pause.endedInSilence)
    }

    private func accept(_ data: Data, _ level: Float) {
        if phase == .awaitingSpeech || monitor == .armed {
            onset?.accept(data, level: level)
            if phase == .awaitingSpeech, let onset, onset.samples >= (automatic ? 12 : 60) * 16000 {
                cancelMedia("未检测到说话声，已取消，未上传音频。")
            }
            return
        }
        guard hearingFollowup || phase == .listening else { return }
        sendAudio(data)
        let action = pause.accept(samples: data.count / 2, rms: level, automatic: automatic)
        switch action {
        case .discard: cancelMedia("未检测到说话声，已停止录音。")
        case .submit: submitVoice()
        case .listen: break
        }
    }

    private func sendAudio(_ data: Data) {
        sendMedia?([
            "action": hearingFollowup ? "speech_audio" : "audio", "id": token, "pcm": data.base64EncodedString()
        ])
    }

    private func closeMicrophone() {
        captureID = nil
        monitor = .off
        onset?.stop()
        onset = nil
        microphone?.stop()
    }

    func toggleMonitor() {
        guard canMonitor else { return }
        if monitor == .off { beginRecording(monitorOnly: true) } else { closeMicrophone() }
    }

    private func armMonitor(afterSpeech: Bool, firstPhrase: Bool = false) {
        onset?.stop()
        onset = SpeechOnset(afterSpeech: afterSpeech, trimLeadIn: firstPhrase, makeDetector: makeVoiceDetector) {
            [weak self] beginning in
            guard let self else { return }
            self.onset = nil
            self.pause = RealtimePause(detectedSpeechSamples: beginning.count / 2)
            if firstPhrase {
                self.phase = .listening
            } else {
                self.monitor = .speaking
                self.sendMedia?(["action": "speech_start", "id": self.token])
            }
            self.sendBufferedAudio(beginning)
        }
        if firstPhrase { phase = .awaitingSpeech } else { monitor = .armed }
    }

    private func beginRecording(monitorOnly: Bool = false) {
        if monitorOnly { monitor = .opening } else { phase = .permission }
        let id = UUID()
        captureID = id
        microphone?.start(
            onChunk: { [weak self] data, level in
                guard let self, self.captureID == id else { return }
                self.accept(data, level)
            },
            onError: { [weak self] message in
                guard let self, self.captureID == id else { return }
                if self.monitor != .off {
                    if self.hearingFollowup { self.sendMedia?(["action": "speech_abort", "id": self.token]) }
                    self.closeMicrophone()
                    self.notice = message
                } else {
                    self.cancelMedia(message)
                }
            },
            onReady: { [weak self] in
                guard let self, self.captureID == id else { return }
                self.armMonitor(afterSpeech: false, firstPhrase: !monitorOnly)
            })
    }

    private func sendBufferedAudio(_ audio: Data) {
        // Stay below the 64 KiB pipe frame limit, even after base64 encoding.
        for offset in stride(from: 0, to: audio.count, by: 40000) { sendAudio(audio.dropFirst(offset).prefix(40000)) }
    }

    private func finishReply(_ event: [String: Any], text: String) {
        let final = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if !final.isEmpty { reply = final }
        switch event["outcome"] as? String {
        case "completed": summary = "模型核对通过  ·  " + summary
        case "needs_input": summary = "待补充信息  ·  " + summary
        case "blocked": summary = "执行受阻  ·  " + summary
        case "answered": summary = "已回答  ·  " + summary
        case "unverified":
            // A streamed claim of success is not a checked result.
            reply = final
            notice = "结果未核实。请先检查桌面，避免重复操作。"
        default: break
        }
        if let count = event["corrections"] as? Int, count > 0 { summary += "  ·  \(count) 次纠偏" }
        if reply.isEmpty && notice.isEmpty { notice = "会话结束，模型没有返回文字。" }
    }

    private func receiveMedia(_ event: [String: Any]) {
        guard let kind = event["type"] as? String else { return }
        let text = event["text"] as? String ?? ""
        if kind == "config" {
            configured = event["configured"] as? Bool == true
            return
        }
        if kind == "list" {
            guard event["app"] as? String == catalogApp else { return }
            loading = false
            catalogError = text
            choices = event["items"] as? [String] ?? []
            return
        }
        guard busy, event["id"] as? String == token else { return }
        if ["done", "error", "cancelled"].contains(kind) {
            let calls = event["calls"] as? Int ?? 0
            let frames = event["frames"] as? Int ?? 0
            summary = "\(calls) 次工具调用  ·  \(frames) 帧画面"
            if phase != .stopping && kind != "error" { notice = "" }
            phase = .idle
            closeMicrophone()
            if kind != "done" && execute { reply = "" }
            if kind == "error" { notice = text }
            if kind == "cancelled" {
                if !text.isEmpty { notice = text }
                if notice.isEmpty { notice = "已停止。" }
            }
            if kind != "done" && calls > 0 { notice += " 已派发的操作可能生效，请先核对。" }
            if kind != "done" && !voice && draft.isEmpty { draft = question }
            if kind == "done" { finishReply(event, text: text) }
            return
        }
        guard phase != .stopping else { return }
        switch kind {
        case "ready":
            guard phase == .connecting else { return }
            if voice { beginRecording() } else { phase = .sending }
        case "speech":
            notice = text
            if event["decision"] as? String == "stop" {
                phase = .stopping
                closeMicrophone()
            }
        case "replanning":
            phase = .thinking
            reply = ""
            notice = ""
        case "thinking": phase = .thinking
        case "executing": phase = .executing
        case "checking": phase = .checking
        case "responding": phase = .responding
        case "text": reply += text
        default: break
        }
    }
}
