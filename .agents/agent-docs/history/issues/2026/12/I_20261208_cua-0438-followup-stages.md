---
topics: ["foreground"]
relations:
  follows: ["I_20261208_0511_cua-0438-d15-066-cura-save-panel-delivery"]
sources: ["cua_issues:issues/CUA-0438/issue.md#L42", "cua_issues:issues/CUA-0438/issue.md#L72", "cua_issues:issues/CUA-0438/issue.md#L85"]
---

# [macOS] Cura 另存面板拒绝定向路径快捷键，前台全局按键可继续 · 调查与处置补记

原卡 `CUA-0438` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为另存面板键盘选路。 优先级待证。

原另存窗口的路径快捷键在选路阶段零派发。后来一次显式全局按键在确认前台的原面板打开路径框，正确导出了 UFP 内的 G-code。

补救同时改变了桌面前台和键的传输路线。独立 AppKit Save 附属面板复现了同样的候选缺失，当前仍不清楚置前后原定向键单独能否成功。

原件 `cua_issues:issues/CUA-0438/issue.md#L42`。

## 本轮接收端对照

按原卡更新日编目，段落未给出独立日期。

标准 NSOpenPanel 与 NSSavePanel 的宿主和视图服务独立采样。附属面板稳定运行且处于后台时，宿主接收器实际收到目标键，定向消息分别送往宿主面板和真实服务 PID/WID，两条路线均未打开路径框。前台夹具对照在焦点保护处停止。 Cura 追加保存链的同窗显式全局按键确实打开路径栏并生成文件。该对照同时改变传输和前台，原定向按键的单变量边界仍需复验。 原生采样与两条派发记录

原件 `cua_issues:issues/CUA-0438/issue.md#L72`。

## 原生另存面板的前台单变量对照

按原卡更新日编目，段落未给出独立日期。

在签名原版 Cura 5.6.0 上切片原批次自有 STL，通过同一 Save to Disk 打开原生另存面板。独立见证应用实际保持前台时，相同面板的 App.press_key("super+shift+g", window=...) 派发前被拦，路径子窗没有打开。目标实际置前后，继续使用同一定向键机制，一次打开独立路径子窗。标准 AppKit 另存 sheet 也验证了相同前后台差异，两种进程级原生接收端的后台对照均未打开。原批次一次显式全局恢复后确实导出了 UFP 内的 G-code。依赖只影响这个系统文件面板命令，可以从结果中确认是否出现路径编辑器。 实机证据

原件 `cua_issues:issues/CUA-0438/issue.md#L85`。

[原记录 · \[macOS\] Cura 另存面板拒绝定向路径快捷键，前台全局按键可继续](I_20261208_0511_cua-0438-d15-066-cura-save-panel-delivery.md) · [同月目录](INDEX.md)
