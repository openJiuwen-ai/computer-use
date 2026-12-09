---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/R200-P009-key-chord-spelling.zh-CN.md"]
---

# 命名按键大小写与符号快捷键

原始问题快照 `R200-P009-key-chord-spelling.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

D03-055 第 23 次调用的小写 super+tab 在公开 SDK 参数检查阶段拒绝，完全没有派发。下一次使用 super+Tab 发出系统切换并实际置前 Preview。候选 5c30f27 只规范化已支持的命名键大小写，沿用原修饰键、字母键和原生映射。三种公开输入作用域都有离线边界覆盖。D03-055 调用与独立桌面验收

D03-060 的真实应用菜单显示 ⌘+。模型传入 super++，SDK 当前使用 + 切分，无法表示字面加号。改传 super+= 后 Preview 放大成功。此符号的物理键和 Shift 组合依布局而定，和命名键大小写单独处理。当前候选没有调整符号解析，需用多个真实布局和应用快捷键核实契约。D03-060 调用和图像验收


来源 `cua_issues:historical/source-records/replay-200-20261108/R200-P009-key-chord-spelling.zh-CN.md`。

[同月目录](INDEX.md)
