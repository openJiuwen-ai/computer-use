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
        }.foregroundStyle(.white).buttonStyle(.plain).tint(accent).environment(\.colorScheme, .dark).alert(
            "允许模型操作电脑？", isPresented: $state.confirm
        ) {
            Button("取消", role: .cancel) {}
            Button("允许操作") { state.execute = true }
        } message: {
            Text("模型可通过本机工具运行代码、操作其他应用。所选窗口只限制画面共享范围。请仅在可信环境使用。")
        }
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
                    let status = state.configured ? (state.busy ? Color.orange : accent) : muted
                    Circle().fill(status).frame(width: 6, height: 6).shadow(color: status.opacity(0.85), radius: 4)
                    Text(state.configured ? state.phase.rawValue : "待配置").font(.system(size: 11, weight: .medium))
                }.foregroundStyle(muted).padding(.horizontal, 9).padding(.vertical, 4).background(
                    .white.opacity(0.055), in: Capsule())
                Spacer(minLength: 0)
            }.overlay(DragArea())
            Button {
                state.settings.toggle()
            } label: {
                icon("slider.horizontal.3")
            }.help("语音和操作设置").accessibilityLabel("语音和操作设置").popover(isPresented: $state.settings) { preferences }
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
                if !state.busy {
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
                        if !state.summary.isEmpty { Text(state.summary).font(.caption).foregroundStyle(muted) }
                        if state.busy && state.reply.isEmpty { Text(waitMessage).foregroundStyle(muted) }
                        Color.clear.frame(height: 1).id("end")
                    }.frame(maxWidth: .infinity, alignment: .leading)
                }.onChange(of: [state.reply, state.summary]) { _ in proxy.scrollTo("end", anchor: .bottom) }
            }
        }.padding(.horizontal, 3).frame(height: state.resultHeight)
    }

    private var waitMessage: String {
        switch state.phase {
        case .permission: return "首次录音请在系统提示中允许麦克风。"
        case .listening: return state.automatic ? "停顿约 1.2 秒自动结束，也可点箭头结束录音。" : "说完点箭头结束录音，获取回复。"
        case .executing: return "正在执行桌面操作。停止前已派发的动作可能生效。"
        case .stopping: return "正在结束会话并释放设备…"
        default: return state.phase.rawValue + "…"
        }
    }

    private var composer: some View {
        VStack(spacing: 10) {
            Group {
                if state.phase == .listening {
                    HStack(spacing: 4) {
                        Image(systemName: "mic.fill").foregroundStyle(accent).padding(.trailing, 6)
                        spectrum.frame(width: 284, height: 36).mask {
                            HStack(spacing: 4) {
                                ForEach(state.levels.indices, id: \.self) { idx in
                                    Capsule().frame(width: 5, height: 4 + 32 * CGFloat(state.levels[idx]))
                                }
                            }
                        }.shadow(color: azure.opacity(0.35), radius: 5)
                        Spacer()
                        Text(String(format: "%02d:%02d", state.seconds / 60, state.seconds % 60)).font(
                            .system(size: 12, design: .monospaced))
                    }
                } else {
                    TextField(
                        "", text: $state.draft, prompt: Text("输入任务，或点麦克风说话…").foregroundColor(muted), axis: .vertical
                    ).textFieldStyle(.plain).font(.system(size: 15)).lineLimit(1...3).focused($focus).onSubmit {
                        submit()
                    }.disabled(state.busy)
                }
            }.frame(height: 56, alignment: state.phase == .listening ? .center : .topLeading)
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
                }.disabled(state.busy).help("切换只观察或允许桌面操作")
                Button {
                    state.list()
                    state.picker = true
                } label: {
                    chip("macwindow", state.target?.title ?? "共享窗口", selected: state.target != nil)
                }.help(state.target.map { $0.app + " · " + $0.title } ?? "只共享一个选定窗口").disabled(state.busy).popover(
                    isPresented: $state.picker
                ) { windowPicker }
                Spacer(minLength: 1)
                if state.busy {
                    Button {
                        state.cancel()
                    } label: {
                        Label("停止", systemImage: "stop.fill").font(.system(size: 13, weight: .medium)).foregroundStyle(
                            .red
                        ).padding(.horizontal, 10).frame(height: 34).background(.red.opacity(0.10), in: Capsule())
                    }.disabled(state.phase == .stopping).fixedSize()
                    if state.phase == .listening {
                        circle("arrow.up", "结束录音并请求回复", enabled: true) { state.finishVoice() }
                    }
                } else {
                    circle("mic.fill", "开始语音输入，音频将实时上传至百炼", enabled: state.canStart) {
                        focus = false
                        state.start(voice: true)
                    }
                    circle("arrow.up", "发送文字", enabled: state.canStart && state.hasText, action: submit)
                        .keyboardShortcut(.return, modifiers: [.command])
                }
            }
        }.padding(13).background(Color.white.opacity(0.055), in: RoundedRectangle(cornerRadius: 15, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: 15, style: .continuous).strokeBorder(
                    spectrum.opacity(focus || state.phase == .listening ? 0.92 : 0.42))
            }
    }

    private func submit() {
        guard state.canStart && state.hasText else { return }
        focus = false
        state.start(voice: false)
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

    private func chip(_ symbol: String, _ title: String, selected: Bool) -> some View {
        HStack(spacing: 5) {
            Image(systemName: symbol)
            Text(verbatim: title).lineLimit(1).truncationMode(.middle)
        }.padding(.horizontal, 9).frame(height: 30).font(.system(size: 12, weight: .medium)).foregroundStyle(
            selected ? accent : Color.white.opacity(0.87)
        ).background(selected ? accent.opacity(0.12) : .white.opacity(0.08), in: Capsule())
    }

    private var hint: some View {
        HStack(spacing: 6) {
            if !state.configured {
                Label("请配置百炼 API Key 与业务空间 ID", systemImage: "exclamationmark.circle")
            } else {
                Label(
                    state.target == nil ? "未共享画面" : "已选 " + (state.target?.app ?? ""),
                    systemImage: state.target == nil ? "eye.slash" : "rectangle.on.rectangle"
                ).lineLimit(1)
                Spacer()
                if state.phase == .listening {
                    Text(state.target == nil ? "实时上传语音至百炼" : "实时上传语音和画面至百炼").foregroundStyle(accent)
                } else {
                    Text(state.busy ? "百炼实时会话" : "⌘ ↩ 发送文字")
                }
            }
        }.font(.system(size: 11)).foregroundStyle(muted).frame(maxWidth: .infinity, alignment: .leading).padding(
            .horizontal, 3)
    }

    private var preferences: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("语音和桌面操作").font(.headline)
            Toggle("停顿后自动结束录音并请求回复", isOn: $state.automatic)
            Toggle("允许全局键鼠输入", isOn: $state.globalInput).disabled(!state.execute)
            Text("全局输入作用于当前焦点。共享窗口只限制采样范围。")
            Divider()
            Text("每次任务开启独立会话。录音时语音实时上传至百炼，文字、所选画面和工具结果也会发给 Qwen Omni，可能产生费用。")
            if !state.configured {
                Text("请设置 DASHSCOPE_API_KEY 和 DASHSCOPE_WORKSPACE_ID，然后重新启动。").textSelection(.enabled)
            }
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
                Button("取消共享") {
                    state.target = nil
                    state.picker = false
                }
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
