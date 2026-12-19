---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/virtualized-descendants-20261016.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# 虚拟子节点的采集时序与有界读取验收

研发或验收记录。日期 2026-10-16 采用来源标明的日期。

2026-10-16。对应 READ-003；修复在 macOS 原生事实采集器，不改模型 API、公共压缩规则或输入路线。本轮解决系统设置离屏文字在采集期间失效的机制，同时验证大型分支不能使已发现的旁支控件失去已取得的信息。整体 GA 验收仍在进行。

macOS 26.6.1（25G76）、Apple Silicon；没有 macOS 14/15 或 Intel 实机证据。

## 机制与选择

旧采集器按广度优先登记远程 AX 对象，稍后才读取其字段。在系统设置的虚拟侧栏中，row 和 cell 仍有效，但 cell 下离屏 AXStaticText 的寿命很短。受控实验区分了这些事实：

取得“声音”的文字对象后立刻读角色和值成功；等 100 ms 后仍成功。

## 验证及边界

本地产物目录 .artifacts/macos-ga-20261016/sidebar-1792113490010131000/ 包含 textlife.json、旧／新独立采集结果、Codex 文本及截图、final-app-report.json、node-facts-differential.json 和构建／回归日志。正式夹具产物为：

.artifacts/v5-virtualized-read-1792114433521655000/（旧驱动机制复现，passed=false, reproduced=true）。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/virtualized-descendants-20261016.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `5a5670be5cca73e1`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/archive/acceptance/2026-10/read/virtualized-descendants-20261016.zh-CN.md)

[同月目录](INDEX.md)
