---
topics: ["verification"]
sources: ["cua-docs:evidence/ax-rendering-pipeline-20261116/linux-native-validation.zh-CN.md"]
---

# [Linux] Linux AT-SPI 原生跨场景验收

研发或验收记录。日期 2026-11-16 采用来源标明的日期。

2026-11-16 在独立 Debian ARM64 QEMU 来宾完成。采用已有验证环境的私有写时复制磁盘，Xvfb、Openbox 和独立会话 D-Bus。来宾网络限制为主机回环管理入口。使用现有 Rust 1.85.1 缓存离线构建原生 ELF 扩展，SDK 和 MCP 由 CPython 3.12.16 加载，真实 Linux 驱动经系统 Python 3.11 访问 AT-SPI。

两个目标分别使用 GTK3 原生文件选择器和 GTK3 原生多列表格。文件选择器显示在临时目录中生成的 37 个样例文件。表格有工具区、纵向导航、三列 33 条记录和已选择的第三行。通过 SDK 采集应用窗口与截图；通过 MCP 执行首次完整读取、第二次显式读取以及本地详情分页。驱动协议账本保存了两次实际观察。 现场记录

原件 `cua-docs:evidence/ax-rendering-pipeline-20261116/linux-native-validation.zh-CN.md`。 内容摘要 `fe18320964628c75`。

[同月目录](INDEX.md)
