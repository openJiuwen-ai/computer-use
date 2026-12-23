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
        }.onExitCommand {
            state.cancel()
            focus = false
            releaseFocus()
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
            if state.canManageResult && !state.question.isEmpty { resultMenu }
            Button(action: close) { icon("xmark") }.help("关闭悬浮窗并停止任务").accessibilityLabel("关闭悬浮窗并停止任务")
        }
    }

    private func icon(_ name: String) -> some View {
        Image(systemName: name).font(.system(size: 14, weight: .medium)).foregroundStyle(muted).frame(
            width: 24, height: 24
        ).contentShape(Rectangle())
    }

    private var resultMenu: some View {
        Menu {
            if !state.reply.isEmpty {
                Button("复制回复") {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(state.reply, forType: .string)
                }
            }
            Button("清除本次显示") { state.clearResult() }
        } label: {
            icon("ellipsis")
        }.menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize().help("更多").accessibilityLabel("更多")
    }

    private var result: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(state.question).font(.system(size: 12, weight: .medium)).foregroundStyle(muted).lineLimit(1)
                .truncationMode(.tail).frame(maxWidth: .infinity, alignment: .leading)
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
        let prompt = state.phase == .listening ? "请说出指令…" : (state.busy ? "点此打断，输入新的要求…" : "输入任务，或点麦克风说话…")
        return TextField(
            "", text: Binding(get: { state.draft }, set: state.editDraft),
            prompt: Text(prompt).foregroundColor(muted), axis: .vertical
        ).textFieldStyle(.plain).font(.system(size: 15)).lineLimit(1...3).focused($focus).accessibilityLabel("任务或纠正指令")
            .simultaneousGesture(TapGesture().onEnded { state.interrupt() }).onSubmit { submit() }
    }

    private var controls: some View {
        HStack(spacing: 10) {
            Label(state.dictating ? "连续语音" : "未开麦", systemImage: state.dictating ? "waveform" : "mic.slash")
                .font(.system(size: 12, weight: .medium)).foregroundStyle(state.dictating ? accent : muted)
            Spacer(minLength: 0)
            if state.remotePhase == .executing {
                Button {
                    state.interrupt()
                    focus = false
                    releaseFocus()
                } label: {
                    Label("停止任务", systemImage: "stop.fill").font(.system(size: 12, weight: .medium))
                        .foregroundStyle(.red).padding(.horizontal, 10).frame(height: 34)
                        .background(.red.opacity(0.10), in: Capsule())
                }.fixedSize().help("停止当前任务，保持麦克风状态")
            }
            if state.phase == .listening || (!state.dictating && state.hasText) {
                circle("arrow.up", state.dictating ? "立即发送本句" : "发送指令", action: submit)
                    .keyboardShortcut(.return, modifiers: [.command])
            }
            if state.dictating {
                Button(action: state.closeMicrophone) {
                    Label("关麦", systemImage: "mic.slash.fill").font(.system(size: 12, weight: .semibold))
                        .foregroundStyle(midnight).padding(.horizontal, 11).frame(height: 34)
                        .background(accent, in: Capsule())
                }.fixedSize().help("关闭麦克风，不发送当前草稿")
            } else {
                circle("mic.fill", "开始连续语音") {
                    focus = false
                    releaseFocus()
                    state.startDictation()
                }
            }
        }.frame(height: 34)
    }

    private func submit() {
        if state.phase == .listening {
            focus = false
            releaseFocus()
            state.sendPhrase()
            return
        }
        guard state.canStart && state.hasText else { return }
        focus = false
        releaseFocus()
        state.submit()
    }

    private func circle(_ symbol: String, _ name: String, action: @escaping () -> Void) -> some View {
        let mic = symbol == "mic.fill"
        return Button(action: action) {
            Image(systemName: symbol).font(.system(size: 16, weight: .semibold))
                .foregroundStyle(mic ? midnight : .white).frame(width: 34, height: 34)
                .background {
                    Circle().fill(
                        LinearGradient(
                            colors: mic ? [accent, .cyan] : [azure, violet], startPoint: .topLeading,
                            endPoint: .bottomTrailing)
                    ).shadow(color: (mic ? accent : violet).opacity(0.32), radius: 7)
                }
        }.help(name).accessibilityLabel(name)
    }

    private var hint: some View {
        HStack(spacing: 6) {
            if state.dictating {
                Text("停顿后自动发送，发完继续听")
                Spacer()
                Text("Esc 取消")
            } else {
                Label(state.busy ? "输入新指令可打断" : "指令与任务画面将发送给模型", systemImage: "display")
                Spacer()
                Text(state.hasText ? "⌘ ↩ 发送" : "点麦克风连续说话")
            }
        }.font(.system(size: 11)).foregroundStyle(muted).frame(maxWidth: .infinity, alignment: .leading).padding(
            .horizontal, 3)
    }
}
