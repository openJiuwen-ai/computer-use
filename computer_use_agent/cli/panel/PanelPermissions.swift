// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import AVFoundation
import Combine
import Speech

/// Driver grants belong to the local driver bundle. Voice grants belong to this panel.
@MainActor final class PanelPermissions: ObservableObject {
    struct Desktop {
        let accessibility: Bool
        let screenCapture: Bool
        let input: Bool
        let parentDriver: Bool

        init?(_ report: [String: Any]) {
            guard let accessibility = report["accessibility"] as? Bool,
                let screenCapture = report["screenCapture"] as? Bool, let input = report["input"] as? Bool
            else { return nil }
            self.accessibility = accessibility
            self.screenCapture = screenCapture
            self.input = input
            self.parentDriver = report["parentDriver"] as? Bool == true
        }

        var missing: [String] {
            var items: [String] = []
            if !accessibility { items.append("辅助功能") }
            if !screenCapture { items.append("屏幕录制") }
            if !input { items.append("键鼠输入") }
            return items
        }
    }

    enum VoiceAccess: String {
        case allowed = "已授权"
        case denied = "未授权"
        case restricted = "受限制"
        case unrequested = "未请求"
        case unknown = "未知"
    }

    @Published var showingDetails = false
    @Published private(set) var desktop: Desktop?
    @Published private(set) var error: String?
    @Published private(set) var microphone = VoiceAccess.unknown
    @Published private(set) var dictation = VoiceAccess.unknown
    @Published private var pending: String?
    private let send: ([String: String]) -> Void
    private var rechecks: Task<Void, Never>?

    init(send: @escaping ([String: String]) -> Void) { self.send = send }

    var checking: Bool { pending != nil }
    var needsGuide: Bool { desktop?.missing.isEmpty == false }

    func start() { if desktop == nil && error == nil { refresh() } }

    func refreshVoice() {
        switch AVCaptureDevice.authorizationStatus(for: .audio) {
        case .authorized: microphone = .allowed
        case .denied: microphone = .denied
        case .restricted: microphone = .restricted
        case .notDetermined: microphone = .unrequested
        @unknown default: microphone = .unknown
        }
        switch SFSpeechRecognizer.authorizationStatus() {
        case .authorized: dictation = .allowed
        case .denied: dictation = .denied
        case .restricted: dictation = .restricted
        case .notDetermined: dictation = .unrequested
        @unknown default: dictation = .unknown
        }
    }

    func refresh() {
        refreshVoice()
        request("check_permissions")
    }

    func openGuide() {
        guard needsGuide, !checking else { return }
        request("open_permission_guide")
        // The guide opens System Settings. Recheck for a bounded interval, never reopen the guide.
        rechecks?.cancel()
        rechecks = Task { [weak self] in
            for delay: UInt64 in [2, 4, 8, 12, 16, 18] {
                do { try await Task.sleep(nanoseconds: delay * 1_000_000_000) } catch { return }
                guard self?.needsGuide == true else { return }
                self?.refresh()
            }
        }
    }

    private func request(_ action: String) {
        guard !checking else { return }
        let id = UUID().uuidString
        pending = id
        // Device checks remain valid across model switches. They never enter a model session.
        send(["action": action, "request": id])
        DispatchQueue.main.asyncAfter(deadline: .now() + 12) { [weak self] in
            self?.receive(["type": "permissions", "request": id, "error": "权限检查超时，请重试。"])
        }
    }

    func receive(_ event: [String: Any]) {
        guard event["type"] as? String == "permissions", let pending, event["request"] as? String == pending else {
            return
        }
        self.pending = nil
        desktop = Desktop(event)
        error = desktop == nil ? (event["error"] as? String ?? "无法确认桌面权限，请重新检查。") : nil
        if !needsGuide { rechecks?.cancel() }
    }
}
