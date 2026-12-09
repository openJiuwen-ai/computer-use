---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/observed-window-reuse-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 显式选择已观察窗口的引用复用

研发或验收记录。日期 2026-09-28 采用来源标明的日期。

便笺后台的只读菜单仍可报告“关闭”等命令 disabled，窗口树也没有暴露其定制关闭按钮。模型多读了几组菜单，最后用文档 Command+W 完成；这轮未修改菜单展示，不能把引用复用通过扩展为此问题已解决。导出面板的大目录还出现观察时间截断，关键路径和文件名控件已保留，但文本成本仍值得优化。

## 机制与选择

窗口目录按原生应用的 catalogScope 生命周期共享，元素与输入状态按工作 App 的 instance 保存。导出窗口建立自己的工作 App 后，它的自动反馈可观察下一层 sheet；原文档获得更新的窗口目录，却没有该 sheet 在另一个工作 App 下的观察。

显式 window(ref) 现在先检查当前 App 是否已有这个窗口的观察；若没有，只在目录生命周期与精确原生窗口生命周期都匹配时，解析到已经观察该窗口的工作 App。模型可直接使用之前看到的元素编号、窗口键盘上下文，无须为换变量重读。

## 验证及边界

旧实现的 SDK 复现明确在 sheet.element("30") 拒绝，尚未派发动作。修复后的 SDK／MCP 回归覆盖直接元素输入、键盘与坐标路由，原 App 范围不扩张，跨应用及生命周期拒绝，隐藏图片／同次调用图片拒绝、下一次调用可用。

原生 CatalogueProbe 建立 Document、Export、Confirmation 三个独立窗口。读取 Confirmation 后，从原 Document 选择同一窗口，不再读取，替换其输入并点击确认。应用的真实回调记录三处值分别为 Document、Export、Only confirmation 你好 🧪；另两处未变。严格 shared、前台辅助关闭，149 次桌面采样全相同。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/read/observed-window-reuse-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `e4eecfc2a28568af`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/read/observed-window-reuse-acceptance.zh-CN.md)

[同月目录](INDEX.md)
