---
topics: ["foreground"]
relations:
  related: ["I_20261018_cua-0006"]
sources: ["cua_issues:issues/CUA-0006/evidence/20261018-B-sync-diagnosis/a-background-event-review.md"]
---

# A 离线背景清空审阅与事件探针边界

研发或验收记录。日期 2026-10-18 采用来源标明的日期。

2026-10-18，Asia/Shanghai。A 未操作 GUI、未附加进程、未运行事件 tap、未改生产代码/驱动。只阅读 B 已取得的现场记录、当前源码和官方资料。新建本报告及原始日志选段，旧证据保持。

长 journal 为 [本机路径]。文件名日期不是本次执行日期。本次相关执行的原始字节另存 A 选段，行号/偏移及 SHA256 在 独立索引，不修改 B 正在写入的原日志。

## 机制与选择

该 TextField 走 .range：全文选择通过 AXSelectedTextRange=0:count 写入，随后 Input.preparedKey("BackSpace") 发送删除键。全选成立证明 AX 选择路线有结果，不证明删除键已经过 AppKit/Chromium 编辑处理。见 NativeReplacementUnit.swift。

BackgroundEvents.prepare 在后台向精确 owner 发送一条0x0d窗口记录；等待30ms并校验目标后保留本地 prepared identity。NativeKeyboardUnit.prepare 请求 requireKeyboardFocus:false，随后以 receiver/readiness 自检确认。这个 confirmed 不是来自应用键盘消费的 ACK。正文使用 CGEvent 的 PID字段40和window字段51，postToPid；readiness、AX局部聚焦及窗口准备记录均不等于实际 NSApplication keyWindow / responder 分发已发生。

## 验证及边界

离线读取 Bili /Applications/哔哩哔哩.app/Contents/Frameworks/Electron Framework.framework/Versions/A/Resources/Info.plist：CFBundleVersion=22.3.27。官方该tag的DEPS使用 Chromium108.0.5359.215。这是依赖版本线索，不证明应用没有私有补丁；不能直接套飞书147行为。Electron v22.3.27 DEPS。

所读 Chromium108 的 RenderWidgetHostViewCocoa 中，performKeyEquivalent要求真正isKeyWindow及firstResponder；普通keyEvent在进入后调用interpretKeyEvents并转发host/IME，key-up没有匹配down时被忽略；window key状态另有OnWindowIsKeyChanged路径。所读路径未发现“inactive时统一缓存到Raise”的直接分支。它证明需要区分窗口key状态、焦点、IME与renderer转发，不能据此认定当前字符已经进入Chromium队列。

原件 `cua_issues:issues/CUA-0006/evidence/20261018-B-sync-diagnosis/a-background-event-review.md`。 内容摘要 `b53e7930f14541b1`。

[相关 · \[macOS\] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界](../../../issues/2026/10/I_20261018_cua-0006.md) · [同月目录](INDEX.md)
