---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d03-022-fixed-keyboard-root-live/worker01-firefox-key-operator.zh-CN.md"]
---

# D03-022 Firefox 固定窗口 Escape 实机对照

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

Worker01 独占期间，以两个独立 no-global MCP 会话观察同一个自有 Firefox 主窗口。父版 726d8b4 和候选 0d3b6d6 都使用 SHA-256 2168d4a5… 的同一签名驱动。检查既有 runtime 树、严格签名、SOURCE_SHA 及只读权限预检。验证器在每个会话首次读取后还会检查实际 SDK 路径、驱动摘要、原生 hello 和同会话 PID/Quartz 绑定。

启动前记录原前台、当前所有受保护窗口、现有 Firefox 进程和非 Firefox 系统默认浏览器。使用既有 desktop census、kernel process birth、精确 argv 和私有 profile，制作新 run 的 owned-native.json。格式见历史证据，只可使用本轮实时新值。前台为独立确认的私有 Firefox，且唯一标题 test_reference.html 的行 PID/CG 精确一致。启动只读验证还须确认原始本地页面、书签星标、无条款及系统提示、目标文件夹和 URL 在私有 Places 中缺席。出现任何条款、登录或权限界面立即停留于现有证据。 历史独立身份格式

原件涉及 前置条件。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d03-022-fixed-keyboard-root-live/worker01-firefox-key-operator.zh-CN.md`。 内容摘要 `89d42e724d35f204`。

[同月目录](INDEX.md)
