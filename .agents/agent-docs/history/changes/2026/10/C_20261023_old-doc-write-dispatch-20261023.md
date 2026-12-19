---
topics: ["action-receipts", "input-routing", "window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-write-dispatch-20261023.zh-CN.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# [Windows] Windows 点击与文字派发：原生复现和定点修复

研发或验收记录。日期 2026-10-23 采用来源标明的日期。

日期：2026-10-23。起点为 505c4a16c31957ad80dc5b467a0000540ac488e5，直接使用当前 editable SDK 和源码构建的 Windows 驱动，不更新插件或重启 Codex。本文在验收过程中更新，未完成的项目明确保留。

目标：依据跨项目调研，先用独立原生窗口复现点击和正文输入问题，再按故障机制修复；不无条件复制线程附加、虚拟哨兵、后台 PostMessage 或额外点击。

## 验证及边界

本记录不代表所有应用或整个 Windows 后端达到 GA。后台坐标传输、IME composition 等未复现的能力差异没有因此自动加入生产实现。

其他并行工作在修改读取模块，因此最终验收额外固定完整Windows源码快照并构建独立驱动。测试只替换独立SDK会话的驱动路径，仍经过真实公开操作链，无行为stub，不更新安装插件。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-write-dispatch-20261023.zh-CN.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `be1fc38ebb293855`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/archive/acceptance/2026-10/control/windows-write-dispatch-20261023.zh-CN.md)

[同月目录](INDEX.md)
