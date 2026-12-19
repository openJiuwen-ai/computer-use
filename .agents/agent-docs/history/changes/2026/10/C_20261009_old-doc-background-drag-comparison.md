---
topics: ["input-routing", "foreground"]
sources: ["cua-programmatic-toolkit:docs/research/control/background-drag-comparison.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 原生滑块后台拖动：开源框架对照

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

前台拖动的基本能力在本测试中已经与两个实测框架相当。 不能由这个样本推导全部应用、跨窗口拖放或文件拖放都相当。

纯后台兼容性仍是独立限制。 不能把当前 dispatched 解释为拖动成功，也不能因为没有效果而自动切前台重放。CUA 和 Peekaboo 值得借鉴的是明确披露拖动对前台和系统鼠标的要求。

## 验证及边界

本地证据目录为 .artifacts/reference-drag-20260929/，由 Git 忽略，不随仓库发布。包含 run.mjs、每组截图、report.json、values.json、dispatch.jsonl 和约 50 ms 间隔的桌面采样。

有效样本目录：own-background-1、own-foreground-1、cua-background-2、cua-foreground-2、peek-background-1、peek-foreground-1。

原件涉及 同一控件实测、源码依据、对本项目的意义、证据与复现。

原件 `cua-programmatic-toolkit:docs/research/control/background-drag-comparison.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `ff751f6963145ae4`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/research/control/background-drag-comparison.zh-CN.md)

[同月目录](INDEX.md)
