---
topics: ["documentation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/web-marker-replacement-20261016.zh-CN.md", "document-revision:ec98eb20b0d23d3323674628e7205785a3aa73e4"]
---

# WebKit 文档文本标记替换与 Mail 复测

研发或验收记录。日期 2026-10-16 采用来源文件或批次日期。

本轮解决缺少普通字符选区的可编辑 WebKit 文档无法全文替换的问题。公开 API、桌面策略、普通输入框路线和观察压缩均未改变，也没有按 Mail 名称选择路线。驱动耗时不是本轮优化目标。

环境：macOS 26.6.1（25G76）、Apple Silicon；Mail 16.0（3864.[网络地址]）。最终驱动 SHA-256 为 dcd01cdb90e49aa33869e5ca18455a3ec403b87250d6d767d3e836e68ad01a62。基线提交 560b3407。

## 验证及边界

本地忽略目录 .artifacts/macos-ga-20261016/web-marker-research/ 保存原始失败、原生范围对照、构建／测试日志、公开 SDK 命令、三步 Mail 原生结果、截图及清理证据。

Apple 参数化 AX 属性读取规定调用和错误处理。当前 Xcode SDK HIServices/AXUIElement.h 的 Text Marker API 定义了原生标记的 CF 类型、创建和端点复制；不据此推断所有应用都实现同名 WebKit 字符串属性。

原件涉及 原因与实现、通用场景验收、Mail 完整任务与定向验证、证据、来源及剩余范围、推送前同步与收束。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/web-marker-replacement-20261016.zh-CN.md`。 版本 `ec98eb20b0d23d3323674628e7205785a3aa73e4`。 内容摘要 `2b96c9f38691094e`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ec98eb20b0d23d3323674628e7205785a3aa73e4/docs/archive/acceptance/2026-10/control/web-marker-replacement-20261016.zh-CN.md)

[同月目录](INDEX.md)
