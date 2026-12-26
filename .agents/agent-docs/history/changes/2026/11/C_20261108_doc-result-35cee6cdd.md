---
topics: ["agent-integration"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d11-012-inkscape-drag-ab/worker01-version-only-001/RESULT.zh-CN.md"]
---

# Worker01 包内 GTK 版本实测

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

只在已获授权的独立诊断目录 [本机路径] 解包签名见证程序。宿主和 Worker01 校验了原生二进制、构建源码、包元数据和签名清单。Worker01 的 ad-hoc 包严格验签通过。程序 SHA-256 为 114d27d7d169210ef84fe1ee10293d92c129424035f3fc0c43d3eae90ce0bfe3，归档 SHA-256 为 cd7f1a5234f7f3483488d0b506add7e37aa58ada0fa6de142d424adfbc862ba9。 签名及源码检查 · 客体验签与原库摘要

直接执行一次 GtkDragStateProbe --version-only。PID 9656 的版本 getter 实际返回 GTK 3.24.51，GTK 和 GDK 符号的装载路径均为 /Applications/Inkscape.app/Contents/Resources/lib/ 下的已装原库。进程退出码 0，标准错误为空，前后台元数据中的前台 ASN 前后相同，结束后无该见证进程。启动参数只进入版本查询分支，在 GTK 初始化、窗口及事件订阅代码之前返回。 真实执行记录

原件 `cua-docs:evidence/replay-200-20261108/catalog/d11-012-inkscape-drag-ab/worker01-version-only-001/RESULT.zh-CN.md`。 内容摘要 `55a9885367051129`。

[同月目录](INDEX.md)
