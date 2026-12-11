---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/outline-observation-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 原生大纲层级的观察验收

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

磁盘工具的“内置 → 宗卷组 → 系统宗卷 → 快照”在屏幕上有层级，旧观察却把这些行作为兄弟展示。原因不是应用没有提供关系：NSOutlineView 可以将可见行平铺在 AXChildren 中，同时通过 AXDisclosedByRow 和 AXDisclosureLevel 表达展开关系。旧采集器未读取后两项。

Swift 现在采集行级别和展开父行，用原生对象相等性映射到同次观察的数字引用。TypeScript 仅在同一 outline 的连续分支内，根据明确父行关系整理展示；两端都提供级别时必须相差一级。循环、跨列表、缺失、顺序及状态冲突不重组，保留文字说明。已有明确关系时同时显示 Parent row: n，不单靠缩进表达展开父行。未观察到的父行不会获得虚构编号，级别本身不构成父子关系。

## 验证及边界

普通 AppKit NSOutlineView 夹具包含两个项目、一个子目录、两个同名 Main.swift。它只实现正常的数据源，不自定义 AX 行树。运行：

可用 COMPUTER_USE_TEST_DRIVER=/absolute/path/to/old-driver 对照旧后端。脚本保存 full 文本、PNG、原生日志与桌面采样；结束时仅终止自己的夹具进程。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/outline-observation-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `7fcde62c4f4a70e4`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/read/outline-observation-acceptance.zh-CN.md)

[同月目录](INDEX.md)
