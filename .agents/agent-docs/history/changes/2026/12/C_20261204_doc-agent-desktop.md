---
topics: ["agent-integration"]
sources: ["computer-use:docs/macos-agent-desktop.md", "document-revision:5cb9241a1d70baffc433d0994308981a5c01eb58"]
---

# 在同一台 Mac 上使用两台 Computer

研发或验收记录。日期 2026-12-04 采用Git 提交日期。

在 B 的 receiver 命令末尾加 --cover-drop，测试页会在拖动期间用另一个接收区盖住原目标。再加 --pointer-drag 可复验用 JavaScript 捕获鼠标、忽略 Escape 的控件。验收同时核对 SDK 的部分派发和清理回执、两个接收区的提交次数，以及页面实际收到的释放位置。

在同一台 Mac 的 Chrome 实测中，HTML5 和 JavaScript 两种遮挡场景的错误提交均为零。正常可见页面上的 HTML5 拖放从公开调用到返回约 0.80 秒，Chrome 将页面标为隐藏时约 5.73 秒。纯 JavaScript 控件上的正常拖放约 6.01 秒，其中包括等待浏览器处理已发出的移动。这项等待只用于 B 的 Chromium 网页元素拖放。网页拖动准备

## 验证及边界

以下结果来自一台运行 macOS 26.6.1 的 Apple silicon Mac。

B 的前台操作。 实测已取得辅助功能权限，SDK 读到了 B 的窗口无障碍树。对 B 的测试编辑器依次调用 editor.click()、editor.type_text(marker, replace=True) 和 app.press_key("super+s")。编辑器记录到一次前台单击和一次前台保存，保存文件的完整内容等于本轮生成的唯一标记。关闭 A 上的 Apple 查看窗口、仅由后台客户端保持连接后，在 B 的新编辑器中用另一标记重复以上操作，结果相同。另已在 B 的终端应用实测按键和文字输入。

原件涉及 1. 在同一台 Mac 上准备两个账号、2. 在 B 安装常驻服务、3. 在 A 配置菜单栏连接器、4. 从 A 使用 SDK、MCP 或 DeepAgent、双账号实机验收、B 的拖放目标在操作中被遮挡。

原件 `computer-use:docs/macos-agent-desktop.md`。 版本 `5cb9241a1d70baffc433d0994308981a5c01eb58`。 内容摘要 `273d069500d9f649`。

[同月目录](INDEX.md)
