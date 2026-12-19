---
topics: ["input-routing", "verification"]
sources: ["cua-programmatic-toolkit:docs/input-generalization-fixes.zh-CN.md", "document-revision:5290f1b5163eeede9ab5047745d7086da270f2bc"]
---

# 跨应用输入问题的修复与验收

研发或验收记录。日期 2026-09-27 采用Git 提交日期。

目标是让模型使用同一组元素点击、输入、粘贴和按键接口完成正常的人机操作，后端处理焦点与响应链。本轮默认 shared，并使用用户已经授权的 COMPUTER_USE_FOREGROUND_ASSIST=1 临时聚焦后恢复；不把这种模式称为完全后台操作。

查看了 CUA type_text 与本地保存的 Peekaboo TypeService.swift：它们提供实际鼠标聚焦、键盘输入、临时前台等兼容路线，并区分输入已发送和效果核实。CUA 的工具说明也明确提示 Electron AX 输入的限制，提供像素输入与 foreground 路线。

## 验证及边界

本项目保留同类实际输入路线，并把可确定的焦点处理收进 Element 操作，避免模型手动选择事件注入策略。对比基准应是具体操作链的真实效果；本轮没有运行这两个项目的完整同题评测，不声称已证明全局性能或成功率超过它们。后续逐项记录真实软件复测，不以 API 未报错代替任务结果。

原件 `cua-programmatic-toolkit:docs/input-generalization-fixes.zh-CN.md`。 版本 `5290f1b5163eeede9ab5047745d7086da270f2bc`。 内容摘要 `de8031656a1f4ae8`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/5290f1b5163eeede9ab5047745d7086da270f2bc/docs/input-generalization-fixes.zh-CN.md)

[同月目录](INDEX.md)
