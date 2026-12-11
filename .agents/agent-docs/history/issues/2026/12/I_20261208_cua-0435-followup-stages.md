---
topics: ["input-routing"]
relations:
  follows: ["I_20261208_0458_cua-0435-d15-055-cura-native-open-panel-paste"]
sources: ["cua_issues:issues/CUA-0435/issue.md#L42", "cua_issues:issues/CUA-0435/issue.md#L66"]
---

# [macOS] Cura 原生打开面板的路径粘贴已派发却保持原值 · 调查与处置补记

原卡 `CUA-0435` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 复核归因与分级

原段落标明的日期。

复核日期 2026-12-08（UTC+08:00）。

项目执行。阶段为粘贴交付机制。 P3。

Cura 原生文件面板已经展示路径输入及焦点，父范围和实际路径子面板都走 clipboard_paste 并派发 ⌘V，仍未填入路径。同一原字段的定向 type_text 一次填入正确路径并打开所需文件。

原回执和逐次路径读回支持定向粘贴机制在这个有效编辑目标上未兑现语义。已确认 SDK 交付缺口。实际快捷键由哪个本地或远端端点消费，以及临时剪贴板读取时机，仍需分别采证。

原件 `cua_issues:issues/CUA-0435/issue.md#L42`。

## 补救与验收

原段落标明的日期。

确认该系统路径层的粘贴限制，并保留同一字段一次后台编辑的已验证恢复。 接收端与效果对照

原件 `cua_issues:issues/CUA-0435/issue.md#L66`。

[原记录 · \[macOS\] Cura 原生打开面板的路径粘贴已派发却保持原值](I_20261208_0458_cua-0435-d15-055-cura-native-open-panel-paste.md) · [同月目录](INDEX.md)
