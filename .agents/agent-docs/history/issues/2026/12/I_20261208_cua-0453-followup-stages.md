---
topics: ["input-routing"]
relations:
  follows: ["I_20261208_0837_cua-0453-d11-004-gimp-picker-and-proof"]
sources: ["cua_issues:issues/CUA-0453/issue.md#L42"]
---

# [macOS] GIMP 配置文件选择器定向粘贴未填入路径 · 调查与处置补记

原卡 `CUA-0453` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

项目执行。阶段为粘贴交付机制。 P3。

GIMP 的原 ICC 文件选择器已经通过定位进入可编辑的路径字段，SDK 放入临时剪贴板并实际投递定向粘贴键后，字段仍空。同一 ICC 路径的定向字符输入一次读回完整。

源轨迹第 21 到 24 步核实了同一文件选择器与同一目标的效果分离。已确认 SDK 粘贴路线在此合法目标的交付缺口，GTK 快捷键、实际接收者和剪贴板恢复时机还需隔离。

原件 `cua_issues:issues/CUA-0453/issue.md#L42`。

[原记录 · \[macOS\] GIMP 配置文件选择器定向粘贴未填入路径](I_20261208_0837_cua-0453-d11-004-gimp-picker-and-proof.md) · [同月目录](INDEX.md)
