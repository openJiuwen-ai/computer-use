// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import Combine

enum DictationEvent {
    case ready
    case transcript(String, final: Bool)
    case failure(String)
}

@MainActor protocol PanelDictation {
    func begin(_ report: @escaping (DictationEvent) -> Void)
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
    private var remotePhase = Phase.idle
    private var session: UUID?
    private var prefix = ""
    private var sendAfterDictation = false

    init(dictation: PanelDictation, send: @escaping ([String: String]) -> Void) {
        self.dictation = dictation
        self.send = send
    }

    static func resultHeight(_ question: String) -> CGFloat { question.isEmpty ? 0 : 84 }
    static func panelHeight(_ result: CGFloat) -> CGFloat { 238 + (result > 0 ? result + 13 : 0) }
    var resultHeight: CGFloat { Self.resultHeight(question) }
    var busy: Bool { phase != .idle }
    var dictating: Bool { session != nil }
    var canStart: Bool { !dictating }
    var hasText: Bool { !draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    func clearResult() {
        guard !busy else { return }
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
        let event = ["type": "text", "text": draft]
        guard let frame = try? JSONSerialization.data(withJSONObject: event), frame.count < 65536 else {
            if question.isEmpty { question = "未发送" }
            notice = "内容过长，请缩短任务后重试。"
            return
        }
        question = draft
        draft = ""
        reply = ""
        notice = ""
        remotePhase = .executing
        phase = .executing
        send(event)
    }

    func startDictation() {
        guard canStart else { return }
        interrupt()  // Stop before the first system permission prompt.
        notice = ""
        prefix = draft
        sendAfterDictation = false
        let id = UUID()
        session = id
        phase = .permission
        dictation.begin { [weak self] event in
            guard let self, self.session == id else { return }
            self.acceptDictation(event)
        }
    }

    func finishDictation(sendText: Bool) {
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
        case .transcript(let text, let final):
            let words = text.trimmingCharacters(in: .whitespacesAndNewlines)
            if !words.isEmpty { draft = prefix + (prefix.isEmpty ? "" : " ") + words }
            guard final else { return }
            endDictation()
            if words.isEmpty { showVoiceError("未识别到完整指令，请检查文字后再发送。") } else if sendAfterDictation { submit() }
        case .failure(let message):
            endDictation()
            showVoiceError(message)
        }
    }

    private func showVoiceError(_ message: String) {
        if question.isEmpty { question = "语音输入" }
        notice = message
    }
}
