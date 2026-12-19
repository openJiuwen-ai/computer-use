---
topics: ["input-routing"]
relations:
  follows: ["I_20261208_0303_cua-0424-island-margin"]
sources: ["cua_issues:issues/CUA-0424/issue.md#L42", "cua_issues:issues/CUA-0424/issue.md#L80"]
---

# [macOS] Blender Smart UV Island Margin 定向点击未进入编辑 · 调查与处置补记

原卡 `CUA-0424` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

待归因。阶段为数值控件编辑启动。 优先级待证。

Island Margin 位于后续 Smart UV 对话框，定向鼠标已派发但没有进入编辑，最终 UV 产物正确。该步骤与打开 Smart UV 菜单是两个输入目标。

已确认失败在派发后进入编辑的阶段。没有证实当时鼠标按放被该字段接收，也没有确认该控件在该点的默认交互确为编辑。

原件 `cua_issues:issues/CUA-0424/issue.md#L42`。

## 同前台的真实指针对照

按原卡更新日编目，段落未给出独立日期。

用 Blender 4.2.23 原 Smart UV Project 对话框，对齐 Island Margin 的数值位置并保留原 ClickOption(count=2)。同一驱动保持 Blender 为真实前台，物理指针离开控件时，定向双击和后续 App.type_text("0.047") 虽均已派发，数值仍未输入。仅把真实指针移到该控件后，定向双击及相同键入就读回 0.047。指针恢复到实验前的位置。对照中的真实全局双击也使一次相同定向键入成功，原输入工程未写入。

该数值控件对实际指针位置有可独立复现的依赖。SDK 可以正确投递事件，控件仍可能不建立编辑器。实际补救是对记录的原截图点做一次 Computer.click 双击，确认进入编辑再写值。影响限制在这一步，直接通过控件读回可确认编辑结果。记录为应用兼容边界。 同一控件与当前驱动的对照

原件 `cua_issues:issues/CUA-0424/issue.md#L80`。

[原记录 · \[macOS\] Blender Smart UV Island Margin 定向点击未进入编辑](I_20261208_0303_cua-0424-island-margin.md) · [同月目录](INDEX.md)
