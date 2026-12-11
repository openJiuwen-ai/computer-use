---
topics: ["agent-integration", "verification"]
sources: ["cua-docs:evidence/replay-200-20261108/environment/d16-041-fiji-runtime-packages/arm64-worker01-qualification/README.zh-CN.md"]
---

# Worker01 D16-041 ARM GUI 资格验证

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

此工具只使用已封存的 Fiji 2.14.0 和 ARM Corretto 11.0.33。原始 Java 引导器 6.0.2 使用原默认 GUI 入口 net.imagej.Main。原 Fiji App 的 x86_64 launcher 无需运行。宿主已验证归档、私有解包、无界面引导和进程级出站限制。真实 GUI 仍须在独占 Worker01 后核验。 启动依据

相同的 ARM Java 11.0.33 运行两组仅数字回环的测试。无 sandbox 的正控向 IPv4 和 IPv6 的两个临时监听端分别发送 TCP 和 UDP 标记。带 sandbox 的进程得到权限错误，两个监听端均未收到连接或数据。带 sandbox 的 Java 版本查询和私有文件读写仍成功。 真实回环证据

## 验证及边界

使用两份精确归档在一次性目录展开并回读了 1224 个运行时条目。相同的 sandbox 允许原 ClassLauncher 查到 Fiji 2.14.0、ImageJ1 1.54f 和 Java 11.0.33。版本见证没有初始化 Fiji 类或打开 GUI。原 TIFF 的 SHA、文件身份及字节前后相同，静态为 512×512、8-bit、单帧。已有私有运行目录时第二次准备被拒绝。 宿主解包证据

原件涉及 已证实的宿主结果、仅供后续独占操作者。

原件 `cua-docs:evidence/replay-200-20261108/environment/d16-041-fiji-runtime-packages/arm64-worker01-qualification/README.zh-CN.md`。 内容摘要 `d7cb6c77ae55cce4`。

[同月目录](INDEX.md)
