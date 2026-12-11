---
topics: ["window-observation"]
relations:
  related: ["I_20261117_cua-0049-schedule-default-button-not-read", "I_20261117_cua-0357-schedule-native-title-resource-keys", "I_20261117_cua-0358-schedule-date-menu-value-channels", "I_20261117_cua-0359-schedule-native-watermark-duplicate-controls", "I_20261117_cua-0360-schedule-repeat-static-items", "I_20261117_cua-0361-schedule-menu-value-misread", "I_20261117_cua-0362-schedule-coverage-scope-ambiguity"]
sources: ["cua-docs:tencent-schedule-ax-audit-20261117.zh-CN.md"]
---

# 腾讯会议预定表单与重复菜单的无障碍归因

研发或验收记录。日期 2026-11-17 采用来源标明的日期。

复核 2026-11-17 15:50–15:52 同一轮的预定表单读取、展开「重复」、选择「每天」及操作说明。比对驱动原始 AX、交付给模型的文字和当时截图。15:44 的前一轮也报告了空窗口标题、资源键和日期取值。 首次报告 · 前一轮报告

空窗口标题和资源键来自腾讯会议。 原始 AXWindow.AXTitle=""。可见的「预定会议」是另一个 AXStaticText，窗口的 AXTitleUIElement 指向空文本。周几、录制、文档、报名等标签的原始 AXValue 已是 atg_week_label_name、meeting_record_title_label、docs_title、questionnaire_setting_title_lable。文档按钮的原始 AXTitle 就是 add_button。SDK 把部分原始键放到带编号的 Native notes，主树按布局呈现为 Field。该 Field 是 SDK 的展示分组。 原始表单 · 交付

原件涉及 重复菜单、项目侧读覆盖与展示。

原件 `cua-docs:tencent-schedule-ax-audit-20261117.zh-CN.md`。 内容摘要 `faf7d2c98e472a81`。

[相关 · 预定窗缺少 AXDefaultButton 值的采样](../../../issues/2026/11/I_20261117_cua-0049-schedule-default-button-not-read.md) · [相关 · \[macOS\] 腾讯会议预定窗标题空、部分原生标签使用资源键](../../../issues/2026/11/I_20261117_cua-0357-schedule-native-title-resource-keys.md) · [相关 · \[macOS\] 腾讯会议日期与菜单当前值使用非 AXValue 通道](../../../issues/2026/11/I_20261117_cua-0358-schedule-date-menu-value-channels.md) · [同月目录](INDEX.md)
