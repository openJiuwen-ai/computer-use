// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import Combine

enum DictationEvent {
    case ready
    case activity(TimeInterval?, audible: Bool, confirmed: Bool)
    case finishing
    case transcript(String, final: Bool)
    case skipped(String)
    case failure(String)
}

@MainActor protocol PanelMicrophone {
    var capturedAt: TimeInterval? { get }
    func start(
        onChunk: @escaping (Data, Float) -> Void, onError: @escaping (String) -> Void, onReady: @escaping () -> Void)
    func flushAvailable()
    func stop()
}

extension PanelMicrophone { var capturedAt: TimeInterval? { nil } }
extension Microphone: PanelMicrophone {}

@MainActor protocol PanelDictation {
    func begin(continuous: Bool, _ report: @escaping (DictationEvent) -> Void)
    func flushAvailable()
    func finish()
    func cancel()
}

extension PanelDictation { func flushAvailable() {} }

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

struct PanelModel: Identifiable {
    let id: String
    let label: String
    let realtime: Bool
    var modeTitle: String { realtime ? "实时模式" : "普通模式" }

    init?(_ item: [String: Any]) {
        guard let id = item["id"] as? String, !id.isEmpty, let label = item["label"] as? String, !label.isEmpty,
            let mode = item["mode"] as? String, mode == "normal" || mode == "realtime"
        else { return nil }
        self.id = id
        self.label = label
        realtime = mode == "realtime"
    }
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
        case followup = "等待追问"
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
    @Published private(set) var realtimeProfile = ""
    @Published private(set) var configError = ""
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
    @Published private(set) var realtime = false
    @Published private(set) var restricted = false
    @Published private(set) var switching: String?
    @Published private(set) var models = [PanelModel]()
    @Published private(set) var currentModel: PanelModel?
    private var requestedModel: PanelModel?
    private var generation: String?
    private var inputs = [String: (draft: String, automatic: Bool)]()
    private var inputKey: String { currentModel?.id ?? (realtime ? "realtime" : "normal") }
    private var normalID = ""
    // Session.submit advances once per text or stop, never for a speech append.
    private var minimumRevision = 0
    private static let receiptUnknown = "补充语句接收状态未知，请以实际任务进度为准。"
    private var utterance = ""
    private var pending = Set<String>()
    private var deferred = [[String: String]]()
    private var localSpeaking = false
    private var joiningTask = false
    private var onsetTime: TimeInterval?
    private var deadline: TimeInterval?
    @Published private(set) var remaining: Int?
    var now: () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }

    private let output: ([String: String]) -> Void
    private let dictation: PanelDictation
    @Published var automatic = true
    @Published private(set) var remotePhase = Phase.idle
    private var session: UUID?
    private var prefix = ""
    private var sendAfterDictation = false
    private var continuous = false

    init(dictation: PanelDictation, send: @escaping ([String: String]) -> Void) {
        self.dictation = dictation
        self.output = send
    }

    convenience init(microphone: PanelMicrophone, realtime: Bool = true, send: @escaping ([String: Any]) -> Void) {
        self.init(dictation: LocalDictation(microphone: microphone)) { send($0) }
        self.realtime = realtime
        self.microphone = microphone
        self.sendMedia = send
    }

    static func resultHeight(_ question: String) -> CGFloat { question.isEmpty ? 0 : 84 }
    static func panelHeight(_ result: CGFloat) -> CGFloat { 238 + (result > 0 ? result + 13 : 0) }
    var resultHeight: CGFloat { Self.resultHeight(question) }
    var busy: Bool { phase != .idle || !pending.isEmpty || !deferred.isEmpty }
    var canMonitor: Bool {
        realtime && [.sending, .thinking, .executing, .checking, .responding, .followup].contains(phase)
            && (phase != .followup || monitor != .off)
    }
    var dictating: Bool { session != nil }
    var canManageResult: Bool { realtime ? !busy : remotePhase == .idle }
    var canStart: Bool { switching == nil && (realtime ? configured && !busy && !loading : !dictating) }
    var canSwitch: Bool { !busy && !loading && !dictating && monitor == .off && remaining == nil && switching == nil }
    var switchTitle: String { models.isEmpty ? "切换模式" : "切换模型" }
    var modeHint: String {
        if switching != nil { return "正在\(switchTitle)，请稍候。" }
        if dictating || monitor != .off { return "请先关麦并等待任务结束，再\(switchTitle)。" }
        if !canSwitch { return "任务或窗口读取结束后可\(switchTitle)。" }
        if let currentModel { return "\(currentModel.label) · \(currentModel.modeTitle) · 点击切换模型" }
        if !realtimeProfile.isEmpty { return "\(realtimeProfile) · 点击切换模式" }
        return "切换普通和实时模式"
    }
    var hasText: Bool { !draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    func clearResult() {
        guard canManageResult else { return }
        summary = ""
        question = ""
        reply = ""
        notice = ""
    }

    private func fits(_ event: [String: Any]) -> Bool {
        var wire = event
        wire["generation"] = generation
        return panelFrame(wire) != nil
    }

    private func send(_ event: [String: String]) {
        var event = event
        event["generation"] = generation
        output(event)
    }

    private func media(_ event: [String: Any]) {
        guard realtime else { return }
        var event = event
        event["generation"] = generation
        sendMedia?(event)
    }

    func switchMode(realtime: Bool) {
        guard canSwitch, models.isEmpty, self.realtime != realtime else { return }
        let id = UUID().uuidString
        switching = id
        send(["action": "switch_mode", "mode": realtime ? "realtime" : "normal", "request": id])
    }

    func switchModel(_ id: String) {
        guard canSwitch, currentModel?.id != id, let model = models.first(where: { $0.id == id }) else { return }
        let request = UUID().uuidString
        switching = request
        requestedModel = model
        send(["action": "switch_model", "modelId": id, "request": request])
    }

    private func readModels(_ event: [String: Any]) {
        guard let id = event["modelId"] as? String else { return }
        let options = (event["models"] as? [[String: Any]])?.compactMap(PanelModel.init) ?? models
        guard let selected = options.first(where: { $0.id == id && $0.realtime == realtime }) else { return }
        models = options
        currentModel = selected
    }

    private func applyConfiguration(_ event: [String: Any]) {
        readModels(event)
        configured = event["configured"] as? Bool == true
        realtimeProfile = realtime ? event["profile"] as? String ?? "" : ""
        configError = realtime && !configured ? event["configError"] as? String ?? "" : ""
    }

    private func acknowledge(_ event: [String: Any]) {
        guard let switching, event["request"] as? String == switching, let mode = event["mode"] as? String,
            ["normal", "realtime"].contains(mode)
        else { return }
        let version = event["generation"] as? String
        let nextRealtime = mode == "realtime"
        let changed = version != nil && version != generation
        if let requestedModel {
            // A failed switch echoes the current model and generation. Never change drafts on failure.
            let expected = changed ? requestedModel : currentModel
            guard event["modelId"] as? String == expected?.id, nextRealtime == expected?.realtime,
                changed || version == generation
            else { return }
        } else if changed != (nextRealtime != realtime) {
            return
        }
        self.switching = nil
        requestedModel = nil
        if changed {
            inputs[inputKey] = (draft, automatic)
            generation = version
            realtime = nextRealtime
            applyConfiguration(event)
            restricted = event["restricted"] as? Bool == true
            (draft, automatic) = inputs.removeValue(forKey: inputKey) ?? ("", true)
            execute = false
            globalInput = false
            target = nil
            choices = []
            catalogApp = ""
            catalogError = ""
            settings = false
            picker = false
            confirm = false
            normalID = ""
            minimumRevision = 0
            token = ""
            clearResult()
        }
        if let text = event["text"] as? String, !text.isEmpty {
            if question.isEmpty { question = changed ? "当前权限范围" : (models.isEmpty ? "模式切换失败" : "模型切换失败") }
            if changed { reply = text } else { notice = text }
        }
    }

    func receive(_ event: [String: Any]) {
        if event["type"] as? String == "mode" { return acknowledge(event) }
        guard event["generation"] as? String == generation else { return }
        if realtime {
            receiveMedia(event)
            return
        }
        if event["type"] as? String == "speech", event["id"] as? String == normalID {
            acknowledgePhrase(event)
            return
        }
        guard event["type"] as? String == "status", let running = event["busy"] as? Bool,
            let text = event["text"] as? String
        else { return }
        if currentModel == nil { readModels(event) }
        if remotePhase == .stopping && running { return }
        if let id = event["id"] as? String {
            guard let revision = Int(id), revision >= minimumRevision else { return }
            minimumRevision = revision
            if normalID != id {
                normalID = id
                pending.removeAll()
                for phrase in deferred { sendPhrase(phrase) }
                deferred.removeAll()
            }
        }
        if question.isEmpty { question = "桌面任务" }
        if notice == Self.receiptUnknown { notice = "" }
        reply = text
        let finished = remotePhase == .executing && !running
        remotePhase = running ? .executing : .idle
        if !dictating { phase = remotePhase }
        if running { resetDeadline() }
        if finished && dictating && continuous { startDeadline() }
    }

    // Stop the desktop job independently of the microphone. The next phrase
    // starts a new task even when the stop acknowledgement is still in flight.
    func interrupt() {
        guard !realtime, remotePhase == .executing || !pending.isEmpty || !deferred.isEmpty else { return }
        remotePhase = .stopping
        normalID = ""
        joiningTask = false
        pending.removeAll()
        deferred.removeAll()
        resetDeadline()
        if !dictating { phase = .stopping }
        minimumRevision += 1
        send(["type": "stop"])
    }

    func cancel() {
        if realtime {
            cancelMedia()
            return
        }
        interrupt()
        if dictating && continuous && !normalID.isEmpty { send(["action": "end_listening", "id": normalID]) }
        if dictating {
            endDictation()
            draft = prefix
        }
    }
}

// The controller owns the desktop job. A status update must never finish local
// dictation, nor should a late recognition result replace a new correction.
extension PanelState {
    func editDraft(_ text: String) {
        guard switching == nil && text != draft else { return }
        if dictating {
            if continuous && !normalID.isEmpty { send(["action": "end_listening", "id": normalID]) }
            endDictation()
        }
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
        guard fits(event) else {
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
        normalID = ""
        minimumRevision += 1
        pending.removeAll()
        deferred.removeAll()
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
        joiningTask = remotePhase == .executing
        if !joiningTask { normalID = "" }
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
            if !normalID.isEmpty { send(["action": "end_listening", "id": normalID]) }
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
        clearListening()
        phase = remotePhase
        dictation.cancel()
    }

    private func acceptDictation(_ event: DictationEvent) {
        switch event {
        case .ready: phase = .listening
        case .activity(let time, let audible, let confirmed):
            if !localSpeaking {
                trackOnset(time, audible: audible)
                if confirmed { localSpeaking = eligibleOnset }
            }
        case .finishing: phase = .submitting
        case .transcript(let text, let final):
            let words = text.trimmingCharacters(in: .whitespacesAndNewlines)
            if !words.isEmpty {
                if continuous {
                    guard localSpeaking || eligibleOnset else {
                        if final {
                            onsetTime = nil
                            phase = .listening
                            draft = prefix
                        }
                        return
                    }
                    localSpeaking = true
                }
                draft = prefix + (prefix.isEmpty ? "" : " ") + words
            }
            if final { completeDictation(words) }
        case .skipped(let message):
            onsetTime = nil
            localSpeaking = false
            draft = prefix
            phase = .listening
            showVoiceError(message)
        case .failure(let message):
            if continuous && !normalID.isEmpty { send(["action": "end_listening", "id": normalID]) }
            endDictation()
            showVoiceError(message)
        }
    }

    private func completeDictation(_ words: String) {
        if !continuous {
            endDictation()
            guard sendAfterDictation else { return }
            guard !words.isEmpty else { return showVoiceError("未识别到完整指令，请检查文字后再发送。") }
            if joiningTask {
                appendPhrase(draft)
                draft = ""
            } else {
                sendDraft()
            }
            return
        }
        defer {
            localSpeaking = false
            onsetTime = nil
        }
        phase = .listening
        guard !words.isEmpty else {
            if draft != prefix { showVoiceError("未识别到完整指令，本句未发送。请再说一次。") }
            draft = prefix
            return
        }
        if remotePhase == .stopping || (remotePhase == .idle && deadline == nil) {
            sendDraft()
            return
        }
        appendPhrase(words)
        draft = prefix
    }

    private func appendPhrase(_ words: String) {
        let event = [
            "type": "speech", "text": words, "utterance": UUID().uuidString, "capturedAt": String(onsetTime ?? now())
        ]
        // A second phrase can finish before the first busy status assigns the task ID.
        if normalID.isEmpty { deferred.append(event) } else { sendPhrase(event) }
    }

    private func sendPhrase(_ event: [String: String]) {
        var event = event
        event["id"] = normalID
        guard let phrase = event["utterance"], fits(event) else { return showVoiceError("本句过长，未发送。") }
        pending.insert(phrase)
        send(event)
        awaitReceipt(phrase)
    }

    private func showVoiceError(_ message: String) {
        if question.isEmpty { question = "语音输入" }
        notice = message
    }
}

// A finished task may still have a buffered, transcribing or unacknowledged phrase.
// Both input paths use the same monotonic cutoff and only one countdown.
extension PanelState {
    private var eligibleOnset: Bool {
        guard let deadline else { return true }
        return (onsetTime ?? now()) < deadline
    }

    private func trackOnset(_ time: TimeInterval?, audible: Bool) {
        if !audible { onsetTime = nil } else if onsetTime == nil { onsetTime = time ?? now() }
    }

    private func resetDeadline() {
        deadline = nil
        remaining = nil
    }

    private func clearListening() {
        resetDeadline()
        localSpeaking = false
        onsetTime = nil
        utterance = ""
        if realtime { pending.removeAll() }
    }

    private func startDeadline() {
        deadline = now() + 5
        refreshListening()
    }

    func refreshListening() {
        guard let deadline else { return }
        let left = deadline - now()
        remaining = max(0, Int(ceil(left)))
        if left <= 0 {
            // The tap may have captured the start of a phrase before its next 100 ms delivery.
            if !localSpeaking && !hearingFollowup && onsetTime == nil {
                if realtime { microphone?.flushAvailable() } else { dictation.flushAvailable() }
                guard self.deadline == deadline else { return }
            }
            // Only a candidate captured before the deadline may finish VAD confirmation.
            // Never extend the window for silence, a new late phrase or a failed submission.
            let awaitingVAD = onsetTime.map { $0 < deadline && left > -1.2 } ?? false
            if !awaitingVAD && !localSpeaking && !hearingFollowup && phase != .submitting {
                // The input pipe is ordered. Muting cannot withdraw an already submitted phrase.
                if !pending.isEmpty {
                    pending.removeAll()
                    notice = Self.receiptUnknown
                }
                if realtime { endMonitoring() } else { finishDictation(sendText: false) }
                return
            }
        }
        let delay = left <= 0 ? 0.1 : min(1, left)
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self] in
            guard let self, self.deadline == deadline else { return }
            self.refreshListening()
        }
    }

    // A muted panel has no listening timer. Never retry a phrase when the receipt is missing.
    private func awaitReceipt(_ phrase: String) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) { [weak self] in
            guard let self, self.pending.remove(phrase) != nil else { return }
            self.notice = Self.receiptUnknown
        }
    }

    private func acknowledgePhrase(_ event: [String: Any]) {
        guard let phrase = event["utterance"] as? String, pending.remove(phrase) != nil else { return }
        notice = event["text"] as? String ?? ""
        if event["accepted"] as? Bool == true {
            resetDeadline()
            if !realtime {
                notice = ""
                remotePhase = .executing
                if !dictating { phase = .executing }
            }
        }
    }
}

// Only the acknowledged realtime mode accepts audio and window-sharing events.
extension PanelState {
    func list(_ app: String = "") {
        guard realtime && !busy && switching == nil else { return }
        catalogApp = app
        choices = []
        catalogError = ""
        loading = true
        media(["action": "list", "app": app])
    }

    private func request(id: String, voice: Bool) -> [String: Any] {
        [
            "action": "start", "id": id, "kind": voice ? "voice" : "text", "text": voice ? "" : draft,
            "continuous": voice, "execute": execute && !restricted,
            "globalInput": execute && globalInput && !restricted, "app": target?.app ?? "",
            "window": target?.title ?? ""
        ]
    }

    func start(voice: Bool) {
        guard realtime && canStart && (voice || hasText) else { return }
        let id = UUID().uuidString
        let event = request(id: id, voice: voice)
        clearResult()
        // Bound the actual UTF-8 frame (including JSON escapes) to the Python reader limit.
        guard fits(event) else {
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
        media(event)
    }

    func cancelMedia(_ message: String = "") {
        guard busy && phase != .stopping else { return }
        phase = .stopping
        notice = message
        closeMicrophone()
        media(["action": "cancel", "id": token])
    }

    func finishVoice() {
        guard hearingFollowup || phase == .listening else { return }
        microphone?.flushAvailable()
        submitVoice()
    }

    private func submitVoice() {
        if hearingFollowup {
            media(["action": "speech_finish", "id": token, "utterance": utterance])
            awaitReceipt(utterance)
        } else {
            guard phase == .listening else { return }
            phase = .sending
            media(["action": "finish", "id": token])
        }
        armMonitor(afterSpeech: !pause.endedInSilence)
    }

    private func accept(_ data: Data, _ level: Float) {
        if phase == .awaitingSpeech || monitor == .armed {
            if monitor == .armed {
                trackOnset(microphone?.capturedAt, audible: level >= 0.001)
                if let deadline, !eligibleOnset && (microphone?.capturedAt ?? now()) >= deadline { return }
            }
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
        var frame = [
            "action": hearingFollowup ? "speech_audio" : "audio", "id": token, "pcm": data.base64EncodedString()
        ]
        if hearingFollowup { frame["utterance"] = utterance }
        media(frame)
    }

    private func closeMicrophone() {
        clearListening()
        captureID = nil
        monitor = .off
        onset?.stop()
        onset = nil
        microphone?.stop()
    }

    func toggleMonitor() {
        guard canMonitor else { return }
        if monitor == .off {
            media(["action": "monitor_on", "id": token])
            beginRecording(monitorOnly: true)
        } else {
            endMonitoring()
        }
    }

    private func endMonitoring() {
        guard monitor != .off else { return }
        if hearingFollowup { media(["action": "speech_abort", "id": token, "utterance": utterance]) }
        closeMicrophone()
        media(["action": "end_listening", "id": token])
    }

    private func armMonitor(afterSpeech: Bool, firstPhrase: Bool = false) {
        onsetTime = nil
        onset?.stop()
        onset = SpeechOnset(afterSpeech: afterSpeech, trimLeadIn: firstPhrase, makeDetector: makeVoiceDetector) {
            [weak self] beginning in
            guard let self else { return }
            self.onset = nil
            self.pause = RealtimePause(detectedSpeechSamples: beginning.count / 2)
            if firstPhrase {
                self.phase = .listening
            } else {
                guard self.eligibleOnset else { return }
                self.monitor = .speaking
                self.utterance = UUID().uuidString
                self.pending.insert(self.utterance)
                self.media([
                    "action": "speech_start", "id": self.token, "utterance": self.utterance,
                    "capturedAt": self.onsetTime ?? self.now()
                ])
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
                    self.endMonitoring()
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
            applyConfiguration(event)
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
        if ["result", "done", "error", "cancelled"].contains(kind) {
            if kind == "result" && (phase == .stopping || monitor == .off) { return }
            let calls = event["calls"] as? Int ?? 0
            let frames = event["frames"] as? Int ?? 0
            summary = "\(calls) 次工具调用  ·  \(frames) 帧画面"
            if kind == "result" {
                notice = ""
                phase = .followup
                finishReply(event, text: text)
                startDeadline()
                return
            }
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
        case "speech": acknowledgePhrase(event)
        case "replanning":
            resetDeadline()
            phase = .thinking
            summary = ""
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
