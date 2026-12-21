// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import Foundation
import Combine

/// Use the PCM clock, independent of window reads and UI animation.
struct SpeechPause {
    enum Decision { case listen, submit, discard }
    private var voiced = 0
    private var quiet = 0
    private(set) var samples = 0
    private var heardSpeech = false

    mutating func accept(samples count: Int, rms: Float, automatic: Bool) -> Decision {
        samples += count
        if rms >= 0.01 {
            voiced += count
            quiet = 0
            if voiced >= 3200 { heardSpeech = true }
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
        case permission = "正在打开麦克风"
        case listening = "正在听"
        case submitting = "正在发送"
        case thinking = "思考中"
        case executing = "操作中"
        case checking = "核对中"
        case responding = "回复中"
        case stopping = "停止中"
    }

    @Published var settings = false
    @Published var picker = false
    @Published var confirm = false
    @Published var configured = false
    @Published var phase = Phase.idle
    @Published var draft = ""
    @Published var question = ""
    @Published var reply = ""
    @Published var notice = ""
    @Published var summary = ""
    @Published var target: SharedWindow?
    @Published var execute = false
    @Published var globalInput = false
    @Published var automatic = true
    @Published var choices: [String] = []
    @Published var catalogApp = ""
    @Published var loading = false
    @Published var catalogError = ""
    @Published var levels = Array(repeating: Float(0), count: 32)
    @Published var seconds = 0

    private var token = ""
    private var voice = false
    private var pause = SpeechPause()
    private let microphone: Microphone
    private let send: ([String: Any]) -> Void

    init(microphone: Microphone, send: @escaping ([String: Any]) -> Void) {
        self.microphone = microphone
        self.send = send
    }

    static func resultHeight(_ question: String, _ reply: String, _ phase: Phase) -> CGFloat {
        if question.isEmpty { return 0 }
        return reply.isEmpty && phase != .idle ? 64 : 132
    }

    static func panelHeight(_ result: CGFloat) -> CGFloat { 238 + (result > 0 ? result + 13 : 0) }

    var resultHeight: CGFloat { Self.resultHeight(question, reply, phase) }
    var busy: Bool { phase != .idle }
    var canStart: Bool { configured && !busy && !loading }
    var hasText: Bool { !draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    func list(_ app: String = "") {
        guard !busy else { return }
        catalogApp = app
        choices = []
        catalogError = ""
        loading = true
        send(["action": "list", "app": app])
    }

    func clearResult() {
        guard !busy else { return }
        question = ""
        reply = ""
        summary = ""
        notice = ""
    }

    func start(voice: Bool) {
        guard canStart && (voice || hasText) else { return }
        let id = UUID().uuidString
        let event: [String: Any] = [
            "action": "start", "id": id, "kind": voice ? "voice" : "text", "text": voice ? "" : draft,
            "execute": execute, "globalInput": execute && globalInput, "app": target?.app ?? "",
            "window": target?.title ?? ""
        ]
        clearResult()
        // Bound the actual UTF-8 frame (including JSON escapes) to the Python reader limit.
        guard let frame = try? JSONSerialization.data(withJSONObject: event), frame.count <= 262144 else {
            question = "未发送"
            notice = "内容过长，请缩短任务后重试。"
            return
        }
        self.voice = voice
        token = id
        phase = .connecting
        question = voice ? "语音任务" : draft
        if !voice { draft = "" }
        pause = SpeechPause()
        seconds = 0
        levels = Array(repeating: 0, count: levels.count)
        send(event)
    }

    func cancel(_ message: String = "") {
        guard busy && phase != .stopping else { return }
        phase = .stopping
        notice = message
        microphone.stop()
        send(["action": "cancel", "id": token])
    }

    func finishVoice() {
        guard phase == .listening else { return }
        phase = .submitting
        microphone.stop()  // Flush the last short chunk before the end marker.
        guard phase == .submitting else { return }
        send(["action": "finish", "id": token])
    }

    private func accept(_ data: Data, _ level: Float) {
        guard phase == .listening || phase == .submitting else { return }
        send(["action": "audio", "id": token, "pcm": data.base64EncodedString()])
        guard phase == .listening else { return }
        levels.removeFirst()
        levels.append(min(1, sqrt(level * 7)))
        let action = pause.accept(samples: data.count / 2, rms: level, automatic: automatic)
        seconds = pause.samples / 16000
        switch action {
        case .discard: cancel("未检测到说话声，已停止录音。")
        case .submit: finishVoice()
        case .listen: break
        }
    }

    private func beginRecording() {
        phase = .permission
        microphone.start(
            onChunk: { [weak self] in self?.accept($0, $1) }, onError: { [weak self] in self?.cancel($0) },
            onReady: { [weak self] in self?.phase = .listening })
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

    func receive(_ event: [String: Any]) {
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
            phase = .idle
            microphone.stop()
            if kind != "done" && execute { reply = "" }
            if kind == "error" { notice = text }
            if kind == "cancelled" && notice.isEmpty { notice = "已停止。" }
            if kind != "done" && calls > 0 { notice += " 已派发的操作可能生效，请先核对。" }
            if kind != "done" && !voice && draft.isEmpty { draft = question }
            summary = "\(calls) 次工具调用  ·  \(frames) 帧画面"
            if kind == "done" { finishReply(event, text: text) }
            return
        }
        guard phase != .stopping else { return }
        switch kind {
        case "ready":
            guard phase == .connecting else { return }
            if voice { beginRecording() } else { phase = .submitting }
        case "thinking": phase = .thinking
        case "executing": phase = .executing
        case "checking": phase = .checking
        case "responding": phase = .responding
        case "text": reply += text
        default: break
        }
    }
}
