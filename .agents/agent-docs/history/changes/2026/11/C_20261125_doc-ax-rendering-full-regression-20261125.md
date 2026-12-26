---
topics: ["window-observation", "verification"]
sources: ["cua-docs:geo-a11y-compress/ax-rendering-full-regression-20261125.zh-CN.md"]
---

# AX 渲染工作树全量回归 · 2026-11-25

研发或验收记录。日期 2026-11-25 采用来源文件或批次日期。

备忘录的父子单元格选择通过了真实操作链，20 份历史窗口采集的输出和元素绑定与存档一致。完整 Python 单测与独立回归合跑仍有 26 项失败，其中 20 项在分支基线上同样失败。合跑报告 · 逐项基线对照

被测实现为 codex/ax-rendering-pipeline 工作树，含尚未提交的改动。干净基线是 a19049da8294af789e6fd7aedfc656db0dcc3014。

## 验证及边界

修正 CLI 取消用例的日志目录隔离，使真正执行 CLI 的子进程也使用临时目录。保留 SIGINT、退出码及工具只执行一次的断言。CLI 测试

实际构建的 macOS wheel 包含 Package.swift 和已打包驱动。仅凭 Swift 源文件判定开发工作树会选中不存在的裸驱动。现在依据后端资源清单识别安装产物，开发工作树继续默认启动裸驱动。用包含 Swift 源文件的最小安装夹具复现修复前失败，修复后安装夹具、真实 wheel 安装与源码工作树用例均通过。驱动选择 · 最小回归

原件涉及 被测版本和口径、当前工作树独有的六项 Python 差异、本轮修正与真实验收。

原件 `cua-docs:geo-a11y-compress/ax-rendering-full-regression-20261125.zh-CN.md`。 内容摘要 `d159ef03e0370055`。

[同月目录](INDEX.md)
