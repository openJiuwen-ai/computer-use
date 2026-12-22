// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import SwiftUI

private let accent = Color(red: 0.23, green: 0.93, blue: 0.96)
private let azure = Color(red: 0.22, green: 0.48, blue: 1)
private let violet = Color(red: 0.65, green: 0.46, blue: 1)
private let midnight = Color(red: 0.024, green: 0.062, blue: 0.135)
private let muted = Color(red: 0.65, green: 0.73, blue: 0.84)
private let spectrum = LinearGradient(colors: [accent, azure, violet], startPoint: .leading, endPoint: .trailing)

private struct DragArea: NSViewRepresentable {
    final class Grip: NSView { override func mouseDown(with event: NSEvent) { window?.performDrag(with: event) } }

    func makeNSView(context: Context) -> Grip { Grip() }
    func updateNSView(_ view: Grip, context: Context) {}
}

struct PanelView: View {
    @ObservedObject var state: PanelState
    @FocusState private var focus: Bool
    let logo: NSImage?
    var releaseFocus: () -> Void
    var close: () -> Void

    var body: some View {
        VStack(spacing: 13) {
            header
            if !state.question.isEmpty { result }
            composer
            hint
        }.padding(16).frame(width: 424).background {
            let edge = RoundedRectangle(cornerRadius: 22, style: .continuous)
            edge.fill(midnight).overlay {
                edge.fill(
                    RadialGradient(
                        colors: [accent.opacity(0.16), .clear], center: .topLeading, startRadius: 0, endRadius: 244))
            }.overlay {
                edge.fill(
                    RadialGradient(
                        colors: [violet.opacity(0.22), .clear], center: .bottomTrailing, startRadius: 0, endRadius: 228)
                )
            }.overlay { edge.strokeBorder(spectrum.opacity(0.52)) }
        }.foregroundStyle(.white).buttonStyle(.plain).tint(accent).environment(\.colorScheme, .dark)
    }

    private var phaseLabel: String {
        if state.phase == .listening && state.remotePhase == .executing { return "操作中 · 正在听" }
        return state.phase.rawValue
    }

    private var header: some View {
        HStack(spacing: 10) {
            HStack(spacing: 10) {
                if let logo {
                    Image(nsImage: logo).resizable().interpolation(.high).scaledToFill().frame(width: 42, height: 42)
                        .frame(width: 38, height: 38).clipShape(RoundedRectangle(cornerRadius: 9)).overlay {
                            RoundedRectangle(cornerRadius: 9).strokeBorder(spectrum.opacity(0.6))
                        }.shadow(color: accent.opacity(0.18), radius: 8)
                }
                Text("Jiuwen CUA").font(.system(size: 17, weight: .semibold, design: .rounded))
                HStack(spacing: 6) {
                    let status = state.busy ? Color.orange : accent
                    Circle().fill(status).frame(width: 6, height: 6).shadow(color: status.opacity(0.85), radius: 4)
                    Text(phaseLabel).font(.system(size: 11, weight: .medium))
                }.foregroundStyle(muted).padding(.horizontal, 9).padding(.vertical, 4).background(
                    .white.opacity(0.055), in: Capsule())
                Spacer(minLength: 0)
            }.overlay(DragArea())
            Button(action: close) { icon("xmark") }.help("关闭悬浮窗并停止任务").accessibilityLabel("关闭悬浮窗并停止任务")
        }
    }

    private func icon(_ name: String) -> some View {
        Image(systemName: name).font(.system(size: 14, weight: .medium)).foregroundStyle(muted).frame(
            width: 24, height: 24
        ).contentShape(Rectangle())
    }

    private var result: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 6) {
                Text(state.question).font(.system(size: 12, weight: .medium)).foregroundStyle(muted).lineLimit(1)
                    .truncationMode(.tail)
                Spacer()
                if state.canManageResult {
                    if !state.reply.isEmpty {
                        Button {
                            NSPasteboard.general.clearContents()
                            NSPasteboard.general.setString(state.reply, forType: .string)
                        } label: {
                            icon("doc.on.doc")
                        }.help("复制回复").accessibilityLabel("复制回复")
                    }
                    Button {
                        state.clearResult()
                    } label: {
                        icon("trash")
                    }.help("清除本次显示").accessibilityLabel("清除本次显示")
                }
            }.frame(height: 24)
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 6) {
                        if !state.reply.isEmpty {
                            Text(verbatim: state.reply).font(.system(size: 14)).lineSpacing(4).textSelection(.enabled)
                        }
                        if !state.notice.isEmpty { Text(state.notice).foregroundStyle(.orange).textSelection(.enabled) }
                        if !state.canManageResult && state.reply.isEmpty {
                            Text(state.remotePhase.rawValue + "…").foregroundStyle(muted)
                        }
                        Color.clear.frame(height: 1).id("end")
                    }.frame(maxWidth: .infinity, alignment: .leading)
                }.onChange(of: [state.reply, state.notice]) { _ in proxy.scrollTo("end", anchor: .bottom)
                }
            }
        }.padding(.horizontal, 3).frame(height: state.resultHeight)
    }

    private var composer: some View {
        VStack(spacing: 10) {
            inputField.frame(height: 56, alignment: .topLeading)
            controls
        }.padding(13).background(Color.white.opacity(0.055), in: RoundedRectangle(cornerRadius: 15, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: 15, style: .continuous).strokeBorder(
                    spectrum.opacity(focus || state.phase == .listening ? 0.92 : 0.42))
            }
    }

    private var inputField: some View {
        let listening = state.automatic ? "请说指令，停顿 1.2 秒自动发送…" : "请说普通话…"
        let prompt = state.phase == .listening ? listening : (state.busy ? "点此打断，输入新的要求…" : "输入任务，或点麦克风说话…")
        return TextField(
            "", text: Binding(get: { state.draft }, set: state.editDraft),
            prompt: Text(prompt).foregroundColor(muted), axis: .vertical
        ).textFieldStyle(.plain).font(.system(size: 15)).lineLimit(1...3).focused($focus).accessibilityLabel("任务或纠正指令")
            .simultaneousGesture(TapGesture().onEnded { state.interrupt() }).onSubmit { submit() }
    }

    private var controls: some View {
        HStack(spacing: 8) {
            if state.dictating {
                Label(state.automatic ? "连续语音" : "单次听写", systemImage: "waveform").font(
                    .system(size: 12, weight: .medium)
                ).foregroundStyle(accent)
            } else {
                Toggle("连续语音", isOn: $state.automatic).toggleStyle(.switch).controlSize(.small).help(
                    "开启后，点麦克风开始本机听写，停顿后自动发送文字并继续听下一句。")
            }
            Spacer()
            Button {
                state.cancel()
                focus = false
                releaseFocus()
            } label: {
                Label(state.dictating && state.remotePhase == .idle ? "取消语音" : "停止并接管", systemImage: "stop.fill").font(
                    .system(size: 13, weight: .medium)
                ).foregroundStyle(.red).padding(.horizontal, 10).frame(height: 34).background(
                    .red.opacity(0.10), in: Capsule())
            }.keyboardShortcut(.escape, modifiers: []).disabled(!state.busy).fixedSize()
            if state.dictating {
                circle("checkmark", "关闭麦克风并保留文字，继续当前任务", enabled: state.automatic || state.phase == .listening) {
                    state.finishDictation(sendText: false)
                }
                circle("arrow.up", "立即发送本句的最终转写", enabled: state.phase == .listening, action: submit).keyboardShortcut(
                    .return, modifiers: [.command])
            } else {
                circle("mic.fill", state.automatic ? "开始连续语音，停顿后自动发送文字" : "打断当前任务并在本机转写普通话", enabled: true) {
                    focus = false
                    releaseFocus()
                    state.startDictation()
                }
                circle("arrow.up", "发送指令", enabled: state.hasText, action: submit).keyboardShortcut(
                    .return, modifiers: [.command])
            }
        }
    }

    private func submit() {
        if state.phase == .listening {
            focus = false
            releaseFocus()
            state.finishDictation(sendText: true)
            return
        }
        guard state.canStart && state.hasText else { return }
        focus = false
        releaseFocus()
        state.submit()
    }

    private func circle(_ symbol: String, _ name: String, enabled: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol).font(.system(size: 16, weight: .semibold)).foregroundStyle(
                enabled ? (symbol == "mic.fill" ? midnight : .white) : muted.opacity(0.52)
            ).frame(width: 34, height: 34).background {
                if enabled {
                    Circle().fill(
                        LinearGradient(
                            colors: symbol == "mic.fill" ? [accent, .cyan] : [azure, violet], startPoint: .topLeading,
                            endPoint: .bottomTrailing)
                    ).shadow(color: (symbol == "mic.fill" ? accent : violet).opacity(0.32), radius: 7)
                } else {
                    Circle().fill(.white.opacity(0.08))
                }
            }
        }.disabled(!enabled).help(name).accessibilityLabel(name)
    }

    private var hint: some View {
        HStack(spacing: 6) {
            if state.dictating {
                Label(state.automatic ? "本机转写 · 发送后继续听" : "本机转写普通话", systemImage: "waveform").foregroundStyle(accent)
                Spacer()
                Text(state.automatic ? "✓ 关麦留稿    ↑ 立即发送" : "✓ 停止录音并编辑    ↑ 结束并发送")
            } else {
                Label(state.busy ? "输入新指令可打断" : "指令与任务画面将发送给模型", systemImage: "display")
                Spacer()
                Text("⌘ ↩ 发送")
            }
        }.font(.system(size: 11)).foregroundStyle(muted).frame(maxWidth: .infinity, alignment: .leading).padding(
            .horizontal, 3)
    }
}
