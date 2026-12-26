---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/runner/gimp-originals.zh-CN.md"]
---

# GIMP 原任务 D11-005、D11-006、D11-008 准备及独立核验

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

三个 attempt-001 已经经冻结清单和原数据集 prepare_attempt.py 生成。在宿主逐字节核对冻结定义和原归档定义，并分别保留原 agent/prompt.md 与本轮执行用的 agent/runner-prompt.md。准备包没有结果、就绪标记或派发。 准备器 · D11-005 计划 · D11-006 计划 · D11-008 计划

D11-005 · 冻结任务没有声明文件。历史 border.xcf 已含路径和描边，散列 3df97da7…，只用于校准结果 · 新的 1200×800 RGB 白底、可编辑居中 Project Orion 文字 120 px、黑色硬圆画笔 8 px、无选区和路径

## 验证及边界

D11-005。 先用真实 GIMP GUI 新建白底 RGB，确定 1200×800。使用文本工具放置 120 px 的可编辑文字，按画布中心对齐并保存能核对字号、边界框和位置的截屏。再设 Paintbrush 硬圆、黑色、8 px，保留只有 Background 和文本的层面板、空路径面板及空输出证据。执行后独立核验文字轮廓路径和至少一个实际控制点。记录 8 px Paintbrush 配置和独立描边像素层，可在任务自有图像短暂隐藏文字验证连续黑色轮廓并恢复。

D11-006。 在同一实际打开的 1600×1000 文档上新建纯蓝 Overlay，加白色蒙版，在蒙版上用约 300 px 黑色软画笔形成居中的透明区域。删除前保存缩略图、画布边界、软度尺寸和 Undo History 的 Paintbrush 行。执行真实 Delete Layer Mask 后保存蒙版消失、蓝色覆盖及当前 Delete Layer Mask 行，以及可回到同一 Paintbrush 行的历史。保持同一实际文档和历史直至交付 actor。

原件涉及 工位交接和安全启动、准备、结果和复位。

原件 `cua-docs:evidence/replay-200-20261108/runner/gimp-originals.zh-CN.md`。 内容摘要 `6c1d9f7e9deac5a9`。

[同月目录](INDEX.md)
