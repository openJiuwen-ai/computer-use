---
topics: ["input-routing"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#38"]
---

# 命名键大小写与符号快捷键的输入编码

200 项回放的历史复盘。按来源文件或批次日期登记。

小写命名键被拒，规范写法已发出同一全局按键并切到 Preview。

D03-055 第 23 次调用的小写 super+tab 在公开 SDK 参数检查阶段拒绝，完全没有派发。下一次使用 super+Tab 发出系统切换并实际置前 Preview。候选 5c30f27 只规范化已支持的命名键大小写，沿用原修饰键、字母键和原生映射。三种公开输入作用域都有离线边界覆盖

5c30f27 经相同 Preview PID 实机对照解决命名键，符号键独立验收。

来源 `cua_issues:historical/replay-200-mechanisms.md#38`。

[同月目录](INDEX.md)
