---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/hosted-window-acceptance.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# 系统视图服务的窗口归属

研发或验收记录。日期 2026-09-27 采用来源标明的日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-27 的 Keynote 文件打开任务出现重复“前往文件夹”弹窗：一个能截图，另一个不能映射到真实窗口；重复 read 也无法解除输入拒绝。

## 机制与选择

系统文件面板可以由另一个进程提供内容。macOS 的 AXFocusedWindow 指向宿主应用的可见窗口，AXFocusedUIElement 却可能指向视图服务的 AXSheet。两者的公开 PID 都是宿主，实际 AX 服务 PID 和原生窗口编号不同；宿主与服务的根节点向下暴露的是同一批原生子控件。

此前后端把服务根节点也当作宿主的独立窗口，将其编号放到宿主窗口列表中查询，当然找不到；模态校验又认为出现了另一个未观察窗口。问题同时影响窗口展示、截图和输入边界，不是改一个点击坐标能够解决。

## 验证及边界

普通 AppKit 测试应用使用未继承的 NSOpenPanel，允许系统使用真实的视图服务。夹具准备步骤调用路径框声明的原生确认动作，确实得到“公开 PID 为宿主、实际 PID 为服务”的 AXSheet 焦点。这个准备步骤仅用于复现原生状态，不是新增的产品输入路线。

修复前：真实文件面板能够输入路径，但随后报“出现新窗口或对话框”，继续读取仍无法提交。修复后：窗口不再重复，相关窗口可截图；对明确的路径输入框发送 Return，然后在文件面板提交，应用实际接收到唯一正确的文件路径，文件内容不变。268 次采样覆盖全程，最大间隔 278 ms；结束时前台、鼠标、修饰键、剪贴板计数恢复。允许临时前台辅助，不声称执行中完全不切换。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/control/hosted-window-acceptance.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `29c6de697509be45`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/control/hosted-window-acceptance.zh-CN.md)

[同月目录](INDEX.md)
