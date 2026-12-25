// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import SwiftUI

let accent = Color(red: 0.23, green: 0.93, blue: 0.96)
private let azure = Color(red: 0.22, green: 0.48, blue: 1)
private let violet = Color(red: 0.65, green: 0.46, blue: 1)
private let midnight = Color(red: 0.024, green: 0.062, blue: 0.135)
let muted = Color(red: 0.65, green: 0.73, blue: 0.84)
private let spectrum = LinearGradient(colors: [accent, azure, violet], startPoint: .leading, endPoint: .trailing)

private struct DragArea: NSViewRepresentable {
    final class Grip: NSView { override func mouseDown(with event: NSEvent) { window?.performDrag(with: event) } }

    func makeNSView(context: Context) -> Grip { Grip() }
    func updateNSView(_ view: Grip, context: Context) {}
}

struct PanelView: View {
    @ObservedObject var state: PanelState
    let permissions: PanelPermissions
    @FocusState private var focus: Bool
    let logo: NSImage?
    var releaseFocus: () -> Void
    var close: () -> Void

    var body: some View {
        VStack(spacing: 13) {
            VStack(spacing: 9) {
                header
                PermissionStrip(permissions: permissions).onChange(of: state.phase == .permission) {
                    if !$0 { permissions.refreshVoice() }
                }
            }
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
        }.foregroundStyle(.white).buttonStyle(.plain).tint(accent).environment(\.colorScheme, .dark).alert(
            "允许模型操作电脑？", isPresented: $state.confirm
        ) {
            Button("取消", role: .cancel) {}
            Button("允许操作") { if !state.restricted { state.execute = true } }
        } message: {
            Text("模型可通过本机工具运行代码、操作其他应用。所选窗口只限制画面共享范围。请仅在可信环境使用。")
        }
    }

    private var phaseLabel: String {
        if state.switching != nil { return "正在" + state.switchTitle }
        if state.sessionReady && !state.busy && state.question.isEmpty { return "新会话已就绪" }
        if let left = state.remaining {
            if state.hearingFollowup { return "正在听追问" }
            return left > 0 ? "可继续提问 · \(left) 秒" : "正在处理语音"
        }
        if state.realtime && state.phase != .stopping {
            let listening = state.phase == .listening || state.hearingFollowup || state.monitor == .armed
            if state.toolRunning && listening { return "操作中 · 正在听" }
            if state.phase == .listening {
                return "正在听 · " + (state.realtimeActivity?.rawValue ?? "上传中")
            }
        }
        if state.hearingFollowup { return "正在听 · 任务继续" }
        if state.monitor == .armed { return state.phase.rawValue + " · 正在听" }
        if state.monitor == .opening { return "正在打开麦克风" }
        if state.phase == .listening && state.remotePhase == .executing { return "操作中 · 正在听" }
        return state.phase.rawValue
    }

    private var header: some View {
        HStack(spacing: 6) {
            HStack(spacing: 8) {
                if let logo {
                    Image(nsImage: logo).resizable().interpolation(.high).scaledToFill().frame(width: 42, height: 42)
                        .frame(width: 38, height: 38).clipShape(RoundedRectangle(cornerRadius: 9)).overlay {
                            RoundedRectangle(cornerRadius: 9).strokeBorder(spectrum.opacity(0.6))
                        }.shadow(color: accent.opacity(0.18), radius: 8)
                }
                VStack(alignment: .leading, spacing: 3) {
                    Text("Jiuwen CUA").font(.system(size: 16, weight: .semibold, design: .rounded)).fixedSize()
                    HStack(spacing: 6) {
                        let status = state.busy ? Color.orange : accent
                        Circle().fill(status).frame(width: 6, height: 6).shadow(color: status.opacity(0.85), radius: 4)
                        Text(phaseLabel).font(.system(size: 11, weight: .medium)).lineLimit(1).help(phaseLabel)
                    }.foregroundStyle(muted)
                }
                Spacer(minLength: 0)
            }.overlay(DragArea())
            modeMenu
            Button(action: state.newSession) {
                Text("新会话").font(.system(size: 12, weight: .medium)).foregroundStyle(
                    state.canNewSession ? accent : muted
                ).padding(.horizontal, 7).frame(height: 28).background(.white.opacity(0.07), in: Capsule())
                    .contentShape(Rectangle())
            }.fixedSize().disabled(!state.canNewSession).keyboardShortcut("n", modifiers: .command).help(
                state.canNewSession ? "清除对话上下文，保留草稿和当前设置（⌘N）" : "请先结束任务、录音或窗口读取")
            if state.realtime {
                Button {
                    state.settings.toggle()
                } label: {
                    icon("gearshape")
                }.help("实时模式设置").popover(isPresented: $state.settings) { preferences }
            }
            Button(action: close) { icon("xmark") }.help("关闭悬浮窗并停止任务").accessibilityLabel("关闭悬浮窗并停止任务")
        }
    }

    private var modeMenu: some View {
        let current = state.currentModel
        let mode = state.realtime ? "实时模式" : "普通模式"
        // The macOS borderless menu collapses the two-line model label and ignores its maximum width.
        return Menu {
            if !state.canSwitch {
                Text(state.modeHint)
            } else if let current {
                Picker("当前模型", selection: Binding(get: { current.id }, set: state.switchModel)) {
                    ForEach(state.models) { model in Text(verbatim: "\(model.label) · \(model.modeTitle)").tag(model.id)
                    }
                }.pickerStyle(.inline).labelsHidden()
            } else {
                Picker("当前模式", selection: Binding(get: { state.realtime }, set: { state.switchMode(realtime: $0) })) {
                    Text("普通模式 · 本机听写").tag(false)
                    Text("实时模式 · 上传语音").tag(true)
                }.pickerStyle(.inline).labelsHidden()
            }
        } label: {
            HStack(spacing: 5) {
                if let current {
                    VStack(alignment: .leading, spacing: 1) {
                        Text(verbatim: current.label).lineLimit(1).truncationMode(.middle)
                        Text(mode).font(.system(size: 10)).foregroundStyle(muted)
                    }.frame(minWidth: 64, maxWidth: state.realtime ? 94 : 120, alignment: .leading)
                } else {
                    Text(mode)
                }
                Image(systemName: "chevron.down").font(.system(size: 9, weight: .bold))
            }.font(.system(size: 12, weight: .semibold)).foregroundStyle(accent).padding(.horizontal, 10).frame(
                height: current == nil ? 28 : 36
            ).background(accent.opacity(0.12), in: Capsule())
        }.menuStyle(.button).buttonStyle(.plain).menuIndicator(.hidden).fixedSize().help(state.modeHint)
            .accessibilityLabel([current?.label, mode, state.switchTitle].compactMap { $0 }.joined(separator: "，"))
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
            Text(state.summary.isEmpty ? state.question : state.summary).font(.system(size: 12, weight: .medium))
                .foregroundStyle(muted).lineLimit(1).truncationMode(.tail).padding(
                    .trailing, state.canManageResult ? 30 : 0
                ).frame(maxWidth: .infinity, alignment: .leading).overlay(alignment: .trailing) {
                    if state.canManageResult { resultMenu }
                }
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 6) {
                        if !state.reply.isEmpty {
                            Text(verbatim: state.reply).font(.system(size: 14)).lineSpacing(4).textSelection(.enabled)
                        }
                        if !state.notice.isEmpty { Text(state.notice).foregroundStyle(.orange).textSelection(.enabled) }
                        if !state.canManageResult && state.reply.isEmpty {
                            Text(phaseLabel + "…").foregroundStyle(muted)
                        }
                        Color.clear.frame(height: 1).id("end")
                    }.frame(maxWidth: .infinity, alignment: .leading)
                }.onChange(of: [state.reply, state.notice]) { _ in proxy.scrollTo("end", anchor: .bottom) }
            }
        }.padding(.horizontal, 3).frame(height: state.resultHeight)
    }

    private var composer: some View {
        VStack(spacing: 10) {
            inputField.frame(height: 56, alignment: .topLeading)
            if state.realtime { mediaControls } else { controls }
        }.disabled(state.switching != nil).padding(13).background(
            Color.white.opacity(0.055), in: RoundedRectangle(cornerRadius: 15, style: .continuous)
        ).overlay {
            RoundedRectangle(cornerRadius: 15, style: .continuous).strokeBorder(
                spectrum.opacity(focus || state.phase == .listening ? 0.92 : 0.42))
        }
    }

    private var inputPrompt: String {
        if state.phase == .awaitingSpeech { return "请说指令，检测到人声后开始上传…" }
        if state.phase == .listening || state.hearingFollowup {
            if state.realtime { return "请说指令，按 ↑ 结束本句…" }
            return state.automatic ? "请说指令，停顿 1.2 秒自动发送…" : "请说普通话…"
        }
        if state.monitor == .armed { return "说话会自动追加，按 Esc 停止任务…" }
        return state.busy ? "可先编辑下一条指令…" : "输入任务，或点麦克风说话…"
    }

    private var inputField: some View {
        return TextField(
            "", text: Binding(get: { state.draft }, set: state.editDraft),
            prompt: Text(inputPrompt).foregroundColor(muted), axis: .vertical
        ).textFieldStyle(.plain).font(.system(size: 15)).lineLimit(1...3).focused($focus).accessibilityLabel("任务或纠正指令")
            .onSubmit { submit() }
    }

    private var controls: some View {
        HStack(spacing: 10) {
            if state.dictating {
                Label(state.automatic ? "连续语音" : "单次听写", systemImage: "waveform").font(
                    .system(size: 12, weight: .medium)
                ).foregroundStyle(accent)
            } else {
                Toggle("连续语音", isOn: $state.automatic).toggleStyle(.switch).controlSize(.small).help(
                    "开麦后在本机听写，自动追加完整语句，任务结束后再听 5 秒。旁人说话也可能被发送。")
            }
            Spacer(minLength: 0)
            if state.remotePhase == .executing {
                Button {
                    state.interrupt()
                    focus = false
                    releaseFocus()
                } label: {
                    Label("停止任务", systemImage: "stop.fill").font(.system(size: 12, weight: .medium)).foregroundStyle(
                        .red
                    ).padding(.horizontal, 10).frame(height: 34).background(.red.opacity(0.10), in: Capsule())
                }.fixedSize().help("停止当前任务，保持麦克风状态")
            }
            if state.phase == .listening || (!state.dictating && state.hasText) {
                circle("arrow.up", state.dictating ? "立即发送本句" : "发送指令", action: submit).keyboardShortcut(
                    .return, modifiers: [.command])
            }
            if state.dictating {
                Button {
                    state.finishDictation(sendText: false)
                } label: {
                    Label("关麦", systemImage: "mic.slash.fill").font(.system(size: 12, weight: .semibold))
                        .foregroundStyle(midnight).padding(.horizontal, 11).frame(height: 34).background(
                            accent, in: Capsule())
                }.fixedSize().help("关闭麦克风，不发送当前草稿").disabled(!state.automatic && state.phase != .listening)
            } else {
                circle("mic.fill", state.automatic ? "开始连续语音，停顿后自动发送文字" : "单次听写普通话，确认后才会发送") {
                    focus = false
                    releaseFocus()
                    state.startDictation()
                }
            }
        }.frame(height: 34)
    }

    private func submit() {
        if state.realtime && (state.phase == .listening || state.hearingFollowup) {
            state.finishVoice()
            return
        }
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

    private func circle(_ symbol: String, _ name: String, enabled: Bool = true, action: @escaping () -> Void)
        -> some View
    {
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
            if state.realtime {
                Label(mediaHint, systemImage: "waveform").foregroundStyle(state.monitor == .armed ? accent : muted)
                Spacer()
                Text(verbatim: state.windowHint).lineLimit(1).truncationMode(.middle)
                    .foregroundStyle(state.target != nil || state.followsWindow ? accent : muted)
            } else if state.dictating {
                Label(state.automatic ? "本机听写 · 自动追加文字" : "本机转写普通话", systemImage: "waveform").foregroundStyle(accent)
                Spacer()
                Text(state.automatic ? "停顿自动发送 · Esc 取消" : "关麦留稿    ↑ 结束并发送")
            } else {
                Label(state.busy ? "按 Esc 停止并接管" : "指令与任务画面将发送给模型", systemImage: "display")
                Spacer()
                Text(state.hasText ? "⌘ ↩ 发送" : (state.automatic ? "点麦克风连续说话" : "点麦克风单次听写"))
            }
        }.font(.system(size: 11)).foregroundStyle(muted).frame(maxWidth: .infinity, alignment: .leading).padding(
            .horizontal, 3)
    }

    private var mediaHint: String {
        if !state.configured { return "请在设置中查看实时模式配置" }
        if state.phase == .awaitingSpeech { return "本机检测中 · 尚未上传音频" }
        if state.canActEarly && state.execute {
            return state.busy ? "边听边做 · Esc 停止任务" : "说完前即可执行已明确的操作"
        }
        if state.phase == .listening { return state.automatic ? "原始语音上传中 · 停顿 1.2 秒自动提交" : "原始语音上传中 · 点 ↑ 提交本句" }
        if state.monitor == .armed { return "自动追加语音 · Esc 停止任务" }
        if state.hearingFollowup { return "正在听补充 · 原任务继续" }
        if state.canMonitor { return "开麦后自动追加语音" }
        return "开麦后持续听 · 检测到人声再上传"
    }

    private var mediaControls: some View {
        HStack(spacing: 8) {
            Button {
                if state.execute {
                    state.execute = false
                    state.globalInput = false
                } else {
                    state.confirm = true
                }
            } label: {
                chip(
                    state.execute ? "cursorarrow.click" : "eye",
                    state.execute ? (state.globalInput ? "全局操作" : "操作桌面") : "只观察", selected: state.execute)
            }.disabled(state.busy || state.restricted).help(state.restricted ? "当前启动范围仅允许观察" : "切换只观察或允许桌面操作")
            Button {
                state.list()
                state.picker = true
            } label: {
                chip("macwindow", state.target?.title ?? (state.followsWindow ? "自动跟随" : "共享窗口"),
                     selected: state.target != nil || state.followsWindow)
            }.help(state.target.map { $0.app + " · " + $0.title } ?? "选择自动跟随、固定窗口或关闭画面上传").disabled(state.busy).popover(
                isPresented: $state.picker
            ) { windowPicker }
            Spacer(minLength: 1)

            if state.busy {
                circle("stop.fill", "停止并接管", enabled: state.phase != .stopping) { state.cancel() }
                if state.canMonitor {
                    let listening = state.monitor != .off
                    circle(
                        listening ? "mic.slash.fill" : "mic.fill", listening ? "关麦，继续当前任务" : "开麦，自动追加语音", enabled: true
                    ) {
                        focus = false
                        releaseFocus()
                        state.toggleMonitor()
                    }
                }
                if state.phase == .listening || state.hearingFollowup {
                    circle("arrow.up", "发送本句并继续听", enabled: true, action: submit).keyboardShortcut(
                        .return, modifiers: [.command])
                }
            } else {
                circle("mic.fill", "本机检测到人声后上传原始语音，任务结束后再听 5 秒", enabled: state.canStart) {
                    focus = false
                    releaseFocus()
                    state.startDictation()
                }
                circle("arrow.up", "发送指令", enabled: state.canStart && state.hasText, action: submit).keyboardShortcut(
                    .return, modifiers: [.command])
            }
        }
    }

    private func chip(_ symbol: String, _ title: String, selected: Bool) -> some View {
        HStack(spacing: 5) {
            Image(systemName: symbol)
            Text(verbatim: title).lineLimit(1).truncationMode(.middle)
        }.padding(.horizontal, 9).frame(height: 30).font(.system(size: 12, weight: .medium)).foregroundStyle(
            selected ? accent : Color.white.opacity(0.87)
        ).background(selected ? accent.opacity(0.12) : .white.opacity(0.08), in: Capsule())
    }

    private var preferences: some View {
        VStack(alignment: .leading, spacing: 14) {
            VStack(alignment: .leading, spacing: 5) {
                Text("实时模型").font(.headline)
                if let current = state.currentModel {
                    Text(verbatim: current.label).fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
                }
                if !state.realtimeProfile.isEmpty && state.realtimeProfile != state.currentModel?.label {
                    Text(verbatim: state.realtimeProfile).fixedSize(horizontal: false, vertical: true).textSelection(
                        .enabled)
                }
                if !state.configured {
                    Text(verbatim: state.configError.isEmpty ? "请检查实时模型配置，然后重新启动。" : state.configError).fixedSize(
                        horizontal: false, vertical: true
                    ).textSelection(.enabled)
                }
            }
            Divider()
            Text("语音和桌面操作").font(.headline)
            Toggle("停顿后自动发送本句", isOn: $state.automatic)
            Toggle("允许全局键鼠输入", isOn: $state.globalInput).disabled(!state.execute)
            Text("全局输入作用于当前焦点。自动跟随会先发送任务开始时的前台窗口画面，再跟随桌面工具定位到的窗口。可在画面菜单中关闭上传。")
            Divider()
            Text(
                "开麦后持续监听，任务结束后再听 5 秒。检测到讲话后，原始语音（含最近最多 3 秒的缓存）会发给当前实时模型。后续语句会自动追加，包括旁人讲话。文字、所选画面和工具结果也会发给该模型，可能额外计费。立即停止请按 Esc 或点击停止。"
            )
        }.toggleStyle(.switch).controlSize(.small).disabled(state.busy).frame(width: 274, alignment: .leading).padding(
            18)
    }

    private var windowPicker: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                if !state.catalogApp.isEmpty {
                    Button {
                        state.list()
                    } label: {
                        Image(systemName: "chevron.left")
                    }.help("返回应用列表")
                }
                Text(state.catalogApp.isEmpty ? "选择应用" : state.catalogApp).font(.headline).lineLimit(1)
                Spacer()
                Button("关闭画面") {
                    state.target = nil
                    state.autoWindow = false
                    state.picker = false
                }
            }
            if state.execute && !state.restricted {
                Button("自动跟随") {
                    state.target = nil
                    state.autoWindow = true
                    state.picker = false
                }
                Text("先上传前台窗口，随后跟随操作目标。下方可固定共享一个窗口。").font(.caption)
            }
            Divider()
            if state.loading {
                ProgressView().controlSize(.small).frame(maxWidth: .infinity)
            } else if state.choices.isEmpty {
                Text(state.catalogError.isEmpty ? "没有标题唯一的可共享窗口。" : state.catalogError)
            } else {
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 2) {
                        ForEach(state.choices, id: \.self) { item in
                            Button {
                                if state.catalogApp.isEmpty {
                                    state.list(item)
                                } else {
                                    state.target = SharedWindow(app: state.catalogApp, title: item)
                                    state.picker = false
                                }
                            } label: {
                                HStack {
                                    Image(systemName: state.catalogApp.isEmpty ? "app" : "macwindow")
                                    Text(verbatim: item).lineLimit(1).truncationMode(.middle)
                                    Spacer()
                                    if state.catalogApp.isEmpty { Image(systemName: "chevron.right").font(.caption) }
                                }.padding(.vertical, 6).contentShape(Rectangle())
                            }.help(item)
                        }
                    }
                }.frame(height: 200)
            }
        }.frame(width: 300, alignment: .leading).padding(16)
    }
}
