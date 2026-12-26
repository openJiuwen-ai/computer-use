---
topics: ["build-runtime"]
sources: ["computer-use:docs/build-from-source.md@d3f06798ca16", "document-revision:d3f06798ca166d64b7aec139998bf9ec8dd3e32e"]
---

# 从源码构建 Computer Use

研发或验收记录。日期 2026-12-01 采用Git 提交日期。

返回 README ／ English

按本指南在目标系统上构建包含平台驱动和 Rust 无障碍读取扩展的 wheel，再把它安装到要操作的电脑。安装后可直接调用 Python SDK、运行项目自带的 DeepAgent，或通过 MCP 接入自己的 Agent。

## 验证及边界

在已登录、解锁的目标桌面中打开终端，进入第 3 步的运行目录，检查权限。Windows 需要交互桌面会话，Linux 需要继承同一图形会话的显示和 D-Bus 环境。

macOS 普通 SDK 调用会在结果中报告缺失的权限。需要配置时，运行第二条命令打开对应的系统设置页和 Jiuwen CUA 授权引导。如果列表里已有 Jiuwen CUA，直接打开开关。如果列表里找不到它，将引导里的 App 拖入列表再打开开关。若无法拖入，点「复制应用路径」并关闭引导，然后在系统设置里点「＋」，按 ⇧⌘G 粘贴路径并打开。如果 macOS 提示退出并重新打开 App，请按系统提示操作，然后重新检查权限。

原件涉及 1. 安装工具链和系统依赖、2. 构建 wheel、3. 在独立环境安装 wheel、4. 检查桌面权限并验证 SDK、5. 运行或接入 Agent、由宿主预选 macOS 取像窗口。

原件 `computer-use:docs/build-from-source.md@d3f06798ca16`。 版本 `d3f06798ca166d64b7aec139998bf9ec8dd3e32e`。 内容摘要 `85fd36ac3af692c5`。

[同月目录](INDEX.md)
