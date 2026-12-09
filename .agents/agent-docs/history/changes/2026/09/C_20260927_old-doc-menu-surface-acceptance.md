---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/menu-surface-acceptance.zh-CN.md", "document-revision:32298d6cdeeb6f12a94b76bf7871c5af265ee959"]
---

# 原生菜单表面与工作窗口（2026-09-27）

研发或验收记录。日期 2026-09-27 采用Git 提交日期。

本次修复来自第二套 macOS 的 Terminal 任务。无窗口应用打开菜单后，菜单可以截图，但后端把它绑定成了 App 的持久工作窗口；Escape 又要求菜单取得普通窗口焦点，导致准备失败，菜单关闭后旧 App 随之失效。普通 AppKit 夹具复现了相同行为，没有使用自定义无障碍实现。

可截图表面、持久工作窗口和当前键盘交互不是同一个概念。菜单通常由独立 WindowServer 表面绘制，由菜单跟踪循环接收键盘；它可以没有 AXFocusedWindow，也不应该被准备成文档窗口。

## 机制与选择

只有同一进程中可见 AXMenu 的原生语义、完整位置尺寸与 popup-menu 层窗口唯一匹配时，才将表面分类为 menu。单凭层级、名称、大小或位置不分类。无法识别的表面继续保留为窗口候选，没有删除截图或原始节点。

原件 `cua-programmatic-toolkit:docs/menu-surface-acceptance.zh-CN.md`。 版本 `32298d6cdeeb6f12a94b76bf7871c5af265ee959`。 内容摘要 `e48e3fe9843a4fcd`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/32298d6cdeeb6f12a94b76bf7871c5af265ee959/docs/menu-surface-acceptance.zh-CN.md)

[同月目录](INDEX.md)
