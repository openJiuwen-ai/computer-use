---
topics: ["foreground", "build-runtime"]
relations:
  follows: ["I_20261121_cua-0211-p4-obsidian-cold-launch"]
sources: ["cua_issues:issues/CUA-0211/issue.md#L36", "cua_issues:issues/CUA-0211/issue.md#L40", "cua_issues:issues/CUA-0211/issue.md#L48"]
---

# [macOS] 原版 Obsidian 冷启动即便要求隐藏仍取得前台 · 调查与处置补记

原卡 `CUA-0211` 中的调查与处置，按各段落注明的日期依据编入 2026-11-26。

## 已实施处理或候选方案

按原卡更新日编目，段落未给出独立日期。

业务计量从归还准确 WPS 后开始，独立记启动影响

原件 `cua_issues:issues/CUA-0211/issue.md#L36`。

## 验证与实际效果

按原卡更新日编目，段落未给出独立日期。

隐藏臂约 729 ms 取得前台，常规臂约 350 ms；两臂都零键鼠启动

原件 `cua_issues:issues/CUA-0211/issue.md#L40`。

## 后续或历史同机制证据

按原卡更新日编目，段落未给出独立日期。

隔离原版 Obsidian 启动取得前台

仅启动新 profile 即改变用户前台，后续可归还

安装版另起独立原库并取得普通窗

现场约 616 ms 首次前台、669 ms 首次在屏；固定 Electron 普通 Show 的动作与采样一致，应用调用栈未知

原件 `cua_issues:issues/CUA-0211/issue.md#L48`。

[原记录 · \[macOS\] 原版 Obsidian 冷启动即便要求隐藏仍取得前台](I_20261121_cua-0211-p4-obsidian-cold-launch.md) · [同月目录](INDEX.md)
