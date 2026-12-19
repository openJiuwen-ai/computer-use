---
topics: ["foreground", "window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/document-title-preparation-20261016.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# 后台窗口准备误点文稿标题：根因、修复与验收

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

日期：2026-10-16。环境为 macOS 26.6.1（25G76）、Apple Silicon。此次只修正后台准备的功能错误；驱动耗时微调已撤回，决定见耗时实验记录。公开 API、协议、读取压缩和默认构建配置均未改变。

TextEdit 独立测试文档编辑后，App.pressKey("super+s") 返回已派发，却打开了文稿名称弹窗，文件没有保存。模型随后关闭弹窗，改用菜单保存才完成。这不是保存键被自动重放或公开元素编号改投，而是请求派发前的窗口准备产生了错误的界面交互。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/document-title-preparation-20261016.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `cd239d86c0d6c789`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/control/document-title-preparation-20261016.zh-CN.md)

[同月目录](INDEX.md)
