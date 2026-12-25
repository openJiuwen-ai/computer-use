// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import SwiftUI

struct PermissionStrip: View {
    @ObservedObject var permissions: PanelPermissions

    private var voiceDenied: Bool { permissions.microphone == .denied || permissions.dictation == .denied }

    private var statusColor: Color {
        if permissions.error != nil || permissions.needsGuide || voiceDenied { return .orange }
        return permissions.desktop == nil ? muted : accent
    }

    var body: some View {
        HStack(spacing: 10) {
            Button {
                permissions.refreshVoice()
                permissions.showingDetails.toggle()
            } label: {
                HStack(spacing: 5) {
                    Image(systemName: voiceDenied ? "mic.slash.fill" : "shield.lefthalf.filled").foregroundStyle(
                        statusColor)
                    Text("本机权限").fontWeight(.semibold)
                    Image(systemName: "chevron.down").font(.system(size: 9))
                }.contentShape(Rectangle())
            }.fixedSize().accessibilityLabel("本机权限，查看详情").help("查看本机桌面与语音权限").popover(
                isPresented: $permissions.showingDetails
            ) { details }
            Divider().frame(height: 12)
            if let desktop = permissions.desktop {
                if permissions.needsGuide {
                    Text(desktop.missing.count == 1 ? "缺少" + desktop.missing[0] : "\(desktop.missing.count) 项未授权")
                        .foregroundStyle(.orange)
                    Spacer(minLength: 0)
                    guideButton
                } else {
                    checkmark("辅助功能")
                    checkmark("屏幕录制")
                    checkmark("键鼠输入")
                    Spacer(minLength: 0)
                }
            } else {
                Text(permissions.checking ? "正在检查桌面权限…" : "检查失败，点本机权限查看详情").foregroundStyle(statusColor)
                Spacer(minLength: 0)
            }
            Button {
                permissions.refresh()
            } label: {
                Image(systemName: "arrow.clockwise").frame(width: 22, height: 22).contentShape(Rectangle())
            }.help("重新检查权限").accessibilityLabel("重新检查权限").disabled(permissions.checking)
        }.font(.system(size: 11, weight: .medium)).lineLimit(1).foregroundStyle(muted).padding(.leading, 9).padding(
            .trailing, 5
        ).frame(height: 28).background(statusColor.opacity(0.065), in: RoundedRectangle(cornerRadius: 9)).onReceive(
            NSWorkspace.shared.notificationCenter.publisher(for: NSWorkspace.didDeactivateApplicationNotification)
        ) { notification in
            let app = notification.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
            if app?.bundleIdentifier == "com.apple.systempreferences" { permissions.refresh() }
        }
    }

    private func checkmark(_ name: String) -> some View {
        HStack(spacing: 4) {
            Image(systemName: "checkmark").fontWeight(.bold).foregroundStyle(accent)
            Text(name)
        }.fixedSize().accessibilityElement(children: .ignore).accessibilityLabel(name + "已授权")
    }

    private var guideButton: some View {
        Button {
            permissions.showingDetails = false
            permissions.openGuide()
        } label: {
            HStack(spacing: 4) {
                Text(permissions.desktop?.parentDriver == true ? "打开系统设置" : "打开授权引导")
                Image(systemName: "arrow.up.right")
            }.font(.system(size: 11, weight: .semibold)).foregroundStyle(.orange)
        }.fixedSize().disabled(permissions.checking)
    }

    private var details: some View {
        VStack(alignment: .leading, spacing: 11) {
            HStack {
                Text("本机桌面权限").font(.headline)
                Spacer()
                if permissions.needsGuide { guideButton }
            }
            if let desktop = permissions.desktop {
                if desktop.parentDriver {
                    Text("开发模式使用启动悬浮窗的终端或开发工具的权限。请在系统设置中为它授权。")
                        .fixedSize(horizontal: false, vertical: true).font(.caption)
                }
                entry("辅助功能", granted: desktop.accessibility)
                entry("屏幕录制", granted: desktop.screenCapture)
                entry("键鼠输入", granted: desktop.input)
            } else {
                Text(permissions.error ?? "正在检查…").foregroundStyle(.orange).fixedSize(horizontal: false, vertical: true)
                if !permissions.checking { Button("重新检查") { permissions.refresh() }.foregroundStyle(accent) }
            }
            Text("仅反映本机驱动的系统授权。任务能否操作桌面或使用全局键鼠仍由当前模式和配置决定。").fixedSize(horizontal: false, vertical: true).font(.caption)
                .foregroundStyle(muted)
            Divider()
            Text("悬浮窗语音权限").font(.headline)
            voice("麦克风", permissions.microphone, pane: "Privacy_Microphone")
            voice("语音识别（本机听写）", permissions.dictation, pane: "Privacy_SpeechRecognition")
            Text("首次使用语音时按需请求。只用文字无需授权语音。").fixedSize(horizontal: false, vertical: true).font(.caption).foregroundStyle(
                muted)
        }.lineLimit(nil).font(.system(size: 12)).foregroundStyle(.primary).frame(width: 290).padding(16).environment(
            \.colorScheme, .dark)
    }

    private func entry(_ label: String, granted: Bool) -> some View {
        HStack {
            Text(label)
            Spacer()
            Text(granted ? "已授权" : "未授权").foregroundStyle(granted ? accent : Color.orange)
        }
    }

    private func voice(_ label: String, _ access: PanelPermissions.VoiceAccess, pane: String) -> some View {
        HStack {
            Text(label)
            Spacer()
            if access == .denied,
                let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?" + pane)
            {
                Button("未授权 · 打开设置 ↗") { NSWorkspace.shared.open(url) }.foregroundStyle(.orange)
            } else {
                Text(access.rawValue).foregroundStyle(access == .allowed ? accent : muted)
            }
        }
    }
}
