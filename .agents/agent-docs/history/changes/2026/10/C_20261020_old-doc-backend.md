---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/status/linux-backend.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# [Linux] Linux 后端实施记录

研发或验收记录。日期 2026-10-20 采用Git 提交日期。

以下是 3f56ec1 读取增量的历史范围和证据；当前文字及动作能力以上方增量为准。

hello 按整个会话选择 3／5；只读 v5 不虚报输入或捕获能力，未支持请求派发前明确拒绝。

## 机制与选择

当前入口（2026-10-12）：Linux 生产驱动仅接受协议 5，直接 AT-SPI／X11 与公共 Python 核心不依赖 Orca；旧代码仅在测试夹具中。安装见 Linux 指南，当前算法见 SDD 第 51 节，新链验收见 v5 账本。以下内容保留当时版本和环境，不能视为当前入口。

当前核对：2026-10-11，源码 676a2d2。默认协议 3 保留既有读写；显式协议 5 已接原始读取、直接文字、对象动作、X11 窗口／桌面截图、指定接收者的按键与粘贴，以及图片／精确元素绑定的指针输入、普通 Gio 安装项启动。公共 Python 负责展示和 Engine，驱动负责原生对象、资源及即时检查；不调用旧 Reader／Control 兜底。其他启动 provider、其余元素／编辑器路线、完整 Wayland 捕获和全部应用验收仍未完成。完整实现及复现入口见 SDD 第 17–28 节。

## 验证及边界

protocol.py · 帧、校验、单执行线程、取消、期限、去重及协调锁

registry.py · 原生窗口生命周期、数字／不透明绑定、快照保留和文字分页

原件 `cua-programmatic-toolkit:docs/status/linux-backend.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `7ffcc8e4c2b9e570`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/status/linux-backend.md)

[同月目录](INDEX.md)
