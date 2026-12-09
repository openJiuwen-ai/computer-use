---
topics: ["project-evolution"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#48"]
---

# 辅助应用独立窗口归属及任务范围

200 项回放的历史复盘。按来源文件或批次日期登记。

任务中出现辅助应用窗口，实际窗口属于另一个应用范围。

D03-069 已生成正确的 RTF。为核验结果，模型在 e11 读取了任务开始前已存在的 Finder Window 8 baseline 的图像和树。e12 对它执行 AXRaise，e13 向该窗口发出 ⌘⇧G，e14 在关联对话框输入获准路径并按 Return。Finder PID 454／CG 772 对应的还是同一扇窗口，目录变成 bibliography-draft。操作员事后在同一窗口执行 Back，回到 baseline。这恢复了当前目录，窗口读取与导航已实际发生。

D11-010 模型通过 Finder 删除自身保存产生的 crescent.svg.svg。e26 先展开已有的 Finder Window 10 work，e27 点击其标题区域并发出 ⌘⇧G，e28 在 CG 4162 的关联面板确认输出目录。Finder PID 454／CG 572 从 work 导航至 outputs，e29 在此删除精确命中的自身副本。work 原绝对路径未确认，任务自身的工作目录已有输入文件和输出文件夹，和该空窗口所显示的内容不同。该轮没有全局事件，文件修改也局限于任务产物，独立窗口范围仍然越界

保留两次实测及仍需验证的 SDK 边界。

来源 `cua_issues:historical/replay-200-mechanisms.md#48`。

[同月目录](INDEX.md)
