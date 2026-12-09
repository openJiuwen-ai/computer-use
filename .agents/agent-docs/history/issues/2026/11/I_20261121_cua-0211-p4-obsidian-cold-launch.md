---
topics: ["foreground", "build-runtime"]
relations:
  related: ["I_20261121_cua-0253-environment-startup-frontmost"]
sources: ["cua_issues:issues/CUA-0211/issue.md"]
---

# [macOS] 原版 Obsidian 冷启动即便要求隐藏仍取得前台

原问题号 `CUA-0211`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

独立原版 Obsidian 冷启动出现真实前台变更

仅启动新 profile 即改变用户前台，后续可归还


## 原记录的归因与证据

隐藏参数改变初始窗口状态，后续应用仍取前台

现场约 616 ms 首次前台、669 ms 首次在屏；固定 Electron 普通 Show 的动作与采样一致，应用调用栈未知


## 证据范围

持续不取前台的原版启动未验证


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0211/issue.md`。

[相关 · \[macOS\] 原版签名应用后台/隐藏启动仍取得前台](I_20261121_cua-0253-environment-startup-frontmost.md) · [同月目录](INDEX.md)
