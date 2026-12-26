---
topics: ["target-binding", "input-routing"]
relations:
  related: ["I_20261121_cua-0177-display-stream-hidden-paste"]
sources: ["cua_issues:issues/CUA-0258/issue.md"]
---

# [macOS] Chromium 隐藏页共享后沿用旧结构接收者误拒粘贴

原问题号 `CUA-0258`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

窗口共享已就绪但剪贴板读取前拒绝一次原 App.paste。


## 原记录的归因与证据

业务派发使用准备前非编辑结构对象，局部准备后同窗口同 WebArea 的接收事实没有更新。


## 证据范围

约 2.192 秒，窗序最大间隔 48.05 ms。共享短时使页面逻辑 visible；首棵纯树另有缺口。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0258/issue.md`。

[相关 · \[macOS\] 持续隐藏 Chromium 原粘贴键到达但编辑器无法消费](I_20261121_cua-0177-display-stream-hidden-paste.md) · [同月目录](INDEX.md)
