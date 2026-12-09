---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/p011-menu-observation-live/attempts/p011-ab-003/README.zh-CN.md"]
---

# P011 Finder 自然对照 003

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

同一 Worker01，按 baseline、candidate 串行。baseline 是 23e1e60420cce0bc0b79772dfe7dee66f62ec18f，candidate 是 d39ffe2e683d4f2ea5323c53261537a632f52a21。两边使用已签名的同一个驱动，SHA-256 416a3b7a741934bf6da68aa0687fbb7278eb36bddcf98a577c74fea72e423b3f。两边的准备工具都使用 baseline SDK，每边的测量工具只使用其清单中的 SDK。准备与测量的原生日志目录分开。

在本目录执行 ./operator.sh check。它只核对宿主现有归档里的源码 ID 和驱动、计划里的素材摘要、启动脚本和日志隔离。准备阶段的 live preflight 会另行检查客体 SOURCE_SHA、严格签名和驱动摘要。

## 机制与选择

Preview 和其他桌面测试明确释放 Worker01 后，由获得独占使用权的操作者执行。保持该租约直到两边恢复并核对完成。

move 独立读取刚创建的文件身份，然后比较 Reveal 前后 Finder 窗口的标题和帧。只有原窗口均保留、恰好新增一个 RecoverTest、目标名称和 inode 是唯一选中项时才发送一次移入废纸篓。确认原路径已消失才导航该窗口进入 Trash。已有 Trash 或无法确认新窗口时停止。

原件 `cua-docs:evidence/replay-200-20261108/p011-menu-observation-live/attempts/p011-ab-003/README.zh-CN.md`。 内容摘要 `3df447567ac2f2fa`。

[同月目录](INDEX.md)
