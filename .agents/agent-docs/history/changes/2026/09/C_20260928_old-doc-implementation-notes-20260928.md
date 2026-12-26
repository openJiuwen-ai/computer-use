---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/implementation-notes-20260928.md", "document-revision:53eea41b8f42428d8b2bf3548056f883aca3d9d2"]
---

# [macOS] macOS 实现

研发或验收记录。日期 2026-09-28 采用来源文件或批次日期。

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

当前已实现 v3 核心契约，保留 Computer → App → Element 的模型接口，包含 23 个公共方法、13 个通信命令。已实现窗口绑定、稳定元素、结构化观察与公共树呈现、写入结果、自动反馈、桌面视觉输入和 v3 会话协议；实际桌面验收与保留范围见 v3 实现进度。接口见 Skill 和当前接口文档。目前只有 macOS 原生后端。

## 验证及边界

本轮输入与跨窗口优化的分项证据见优化实施验收。构建后可执行 npm run test:element-input、npm run test:windows、npm run test:native-window；这些脚本只操作各自创建的测试窗口。验收覆盖范围与完整 ReAct 任务验收分开记录。

npm run test:auxiliary 创建应用包内、包外两个同名子进程窗口，检查窗口归属、无 AX 截图点击、非可见窗口标记和关闭后的引用失效。加 COMPUTER_USE_TEST_HELPER_AX=1 可验收辅助窗口有 AX 内容时的同一编号与操作路径。这些测试也独立采样 shared 模式的前台、鼠标、修饰键和剪贴板状态。

原件涉及 构建与运行、Agent 调用、操作预览、后台实现与边界。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/implementation-notes-20260928.md`。 版本 `53eea41b8f42428d8b2bf3548056f883aca3d9d2`。 内容摘要 `453d4420488f041f`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/53eea41b8f42428d8b2bf3548056f883aca3d9d2/docs/archive/acceptance/2026-09/integration/implementation-notes-20260928.md)

[同月目录](INDEX.md)
