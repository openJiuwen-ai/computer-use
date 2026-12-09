---
topics: ["project-evolution"]
relations:
  follows: ["I_20261116_cua-0033"]
sources: ["cua_issues:windows/issues/CUA-0033/issue.md#L22", "cua_issues:windows/issues/CUA-0033/issue.md#L36"]
---

# [Windows] 已采集的窗口树因描述字段的详情校验失败而无法交付 · 调查与处置补记

原卡 `CUA-0033` 中的调查与处置，按各段落注明的日期依据编入 2026-11-16。

## 观察

原段落标明的日期。

17:03–17:18，Windows 11 26200，Mac DeepAgent 经远端 Windows MCP 操作腾讯会议。预定会议先后被识别为窗口 20、26、28。窗口 20 的直接全文读取尝试 #36 和 #37 已返回 ValueError: Native description destination has no captured detail supplement。窗口 28 的自动观察和显式 app.read(view="tree", window=28) 也出现同样错误，显式重试三次均失败。同一窗口 28 的图像可以交付。日志里后续多次 view="image" 明确只请求图像。 窗口 20 的错误 · 窗口 28 的错误 · 重试结果

原件 `cua_issues:windows/issues/CUA-0033/issue.md#L22`。

## 修复验收

原段落标明的日期。

Windows 实机隔离候选，基线提交 a24bc1f5 加工作树修复，CPython 3.12 / MSVC release 扩展 SHA-256 532e7936726100e9d6d7582ef54d5976f6f8927298b94dd149beb4e54c96b76d。公开 SDK 显式读取已打开的预定窗口时，两次各采到 162 个节点声明并成功交付。首次包含五个关键标签、154 个展示引用和细读入口，主题编号可解析。真实 MCP stdio 首次显式全文返回相同文本，再读报告树未变化。该轮只读取现有表单，开窗后的自动观察和后续操作需分别复验。

原件 `cua_issues:windows/issues/CUA-0033/issue.md#L36`。

[原记录 · \[Windows\] 已采集的窗口树因描述字段的详情校验失败而无法交付](I_20261116_cua-0033.md) · [同月目录](INDEX.md)
