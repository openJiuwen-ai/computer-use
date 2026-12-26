---
topics: ["window-observation", "architecture"]
sources: ["cua-docs:accessibility-rendering-pipeline-current-20261123.zh-CN.md"]
---

# 当前无障碍渲染管线

研发或验收记录。日期 2026-11-23 采用来源标明的日期。

2026-11-23 对照 codex/ax-rendering-pipeline 工作树源码。基底提交为 3e5cc9ab，本文包含其上已有的未提交修改。主线取面向模型的普通公开窗口树读取，以 macOS 说明原生采集。跨应用样本和扰动实验沿用同日实测记录。

确定观察范围（Python） · App 实例、指定或当前窗口、已确认的关联界面、请求视图。窗口成员分别采集。显式菜单路径有自己的读取入口。 · 具体目标、待采集组件和范围。图像是独立组件，普通窗口树的排版直接使用 AX 报告的几何。公开入口 · 窗口与组件

原件涉及 从读取到交付、几何阶段的实际顺序、为什么相同管线会给出不同阅读体验。

原件 `cua-docs:accessibility-rendering-pipeline-current-20261123.zh-CN.md`。 内容摘要 `73a894f797025dd1`。

[同月目录](INDEX.md)
