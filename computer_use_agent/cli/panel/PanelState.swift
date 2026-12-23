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

@MainActor protocol PanelDictation {
    func begin(continuous: Bool, _ report: @escaping (DictationEvent) -> Void)
    func finish()
    func cancel()
}

@MainActor final class PanelState: ObservableObject {
    enum Phase: String {
        case idle = "就绪"
        case permission = "正在打开麦克风"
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

    static func resultHeight(_ question: String) -> CGFloat { question.isEmpty ? 0 : 84 }
    static func panelHeight(_ result: CGFloat) -> CGFloat { 238 + (result > 0 ? result + 13 : 0) }
    var resultHeight: CGFloat { Self.resultHeight(question) }
    var busy: Bool { phase != .idle }
    var dictating: Bool { session != nil }
    var canManageResult: Bool { remotePhase == .idle }
    var canStart: Bool { !dictating }
    var hasText: Bool { !draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    func clearResult() {
        guard canManageResult else { return }
        question = ""
        reply = ""
        notice = ""
    }

    func receive(_ event: [String: Any]) {
        guard event["type"] as? String == "status", let running = event["busy"] as? Bool,
              let text = event["text"] as? String else { return }
        if question.isEmpty { question = "实时桌面" }
        reply = text
        if remotePhase == .stopping && running { return }
        remotePhase = running ? .executing : .idle
        if !dictating { phase = remotePhase }
    }

    func cancel() {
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
        sendDraft()
    }

    private func sendDraft() {
        let event = ["type": "text", "text": draft]
        guard let frame = try? JSONSerialization.data(withJSONObject: event), frame.count < 65536 else {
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
