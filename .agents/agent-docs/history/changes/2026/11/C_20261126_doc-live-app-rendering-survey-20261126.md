---
topics: ["window-observation"]
sources: ["cua-docs:geo-a11y-compress/live-app-rendering-survey-20261126.zh-CN.md"]
---

# 36 个真实应用的无障碍实读调查

研发或验收记录。日期 2026-11-26 采用来源标明的日期。

2026-11-26 · macOS 现场采集 · ax-rendering-pipeline 工作树

结论：普通表单与规则键盘已能接近腾讯会议的效果，长文档和密集列表仍有明显差距。 腾讯会议用一行同时给出“重复”、菜单按钮编号、当前值和展开动作。预览的多页文档却用了 2,010 行，其中 930 行去掉编号和缩进后完全相同，只有 container (disabled)。LibreOffice 对照表中的三个值及其格址全部正确，但用 235 行才展示完窗口，其中 128 行只重复空选区。下一轮最能改变模型体验的是让这些重复结构少占正文，同时保留能定位和操作的对象。

## 机制与选择

腾讯会议返回 58 行、2,504 字符，主题、开始日期、时长、重复类型都能定位。“重复”这一行包含 21 菜单按钮、当前值“不重复”和动作 Shows the menu。计算器返回 30 行，数字和运算按视觉行排列，每个按键仍有独立编号。这两种输出适合作为保护样本。腾讯会议主题输入框仍附带“边界在所读窗口之外”的标记，本轮未验证其真实点击范围。

App Store 返回 176 行，92 行含 Index:，16 行含 ，其中 10 行满足“只有索引或禁用节的索引，可附不可用动作”的严格模式。例如 36 节 (disabled) Index: 0。同一工具输出也明确提示采集不完整。这里同时存在覆盖与呈现两件事，只优化其中之一不会解决另一方。

## 验证及边界

自然样本采于北京时间 16:53–16:56，已知文档补采至 17:04。macOS 26.6.1 (25G76)，分支 codex/ax-rendering-pipeline，基点 a3f4eb8fc96e32d588f177f8446af49350c09fca，含该工作树已有的未提交修改。

原始帧、完整工具文本、采样和统计脚本仅保存在本机受限目录 ~/.computer-use/replay/live-ax-survey-20261126-FdqerA/，供复核；文档目录仅保存脱敏报告和数字明细。Windows 帧来自 ~/.computer-use/replay/windows-ax-root-20261126/deliver.tar。

原件 `cua-docs:geo-a11y-compress/live-app-rendering-survey-20261126.zh-CN.md`。 内容摘要 `6d39fa79347c9658`。

[同月目录](INDEX.md)
