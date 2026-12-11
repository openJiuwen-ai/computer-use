---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/proposals/linux-backend.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# [Linux] Linux 原生后端方案

设计或调查。日期 2026-10-20 采用Git 提交日期。

保留现有 Agent API、MCP 工具和 TypeScript 展示层，新增一个用 Python 实现现有协议的 Linux 驱动。首版将 GNOME Orca 作为必需依赖，直接导入其 Python 模块，复用无障碍对象访问与操作封装，减少开发和调试负担；通过 X11 或 Wayland 适配截图与真实输入。首个可用版本聚焦 X11 独立桌面。

目标仍然是：模型看到接近人所理解的窗口、控件和文本，直接表达点击、输入、提交；后端处理窗口身份、真实编辑器、输入路线和操作清理。无障碍不完整时，保留结构和未知，并提供能实际操作的视觉路线。

## 机制与选择

状态：2026-10-08 按“深入复用 Orca，解耦 AT-SPI 与显示系统”修订并实现。X11 完整操作链与 GNOME Wayland 主桌面的原生控件操作已分别验收；Wayland 的截图和模拟键鼠仍未实现。具体依赖组合、原始失败和证据以实施记录为准，安装见Linux 指南。调研基线 Git HEAD 为 97bb4274b0b2cca6eaa771c78b3a3ac5a5b82c8b，包含当时尚未提交的改动。

设计遵循 AGENTS.md 和总体设计。外部实现、固定提交与证据边界见 Linux 开源实现调研。本文中的支持范围均为计划，不改变当前支持状态。

## 验证及边界

正式展开完整后端前，用同一套原生 fixture 验证四项：

干净环境安装固定版本 Orca，实际后端解释器直接导入并调用所需模块；无需启动读屏器，事件后缓存更新，缺失或不兼容依赖明确报告。

原件 `cua-programmatic-toolkit:docs/proposals/linux-backend.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `99b227e863a810c5`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/proposals/linux-backend.zh-CN.md)

[同月目录](INDEX.md)
