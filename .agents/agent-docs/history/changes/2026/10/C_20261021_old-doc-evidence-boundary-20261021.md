---
topics: ["target-binding", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/evidence-boundary-20261021.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# 窗口证据状态与当前接收者：2026-10-21 实施验收

研发或验收记录。日期 2026-10-21 采用来源文件或批次日期。

状态：本轮实现、离线检查、macOS 原生 fixture 和 TextEdit 真实软件复验已通过。 Windows／Linux 仍仅有离线与编译证据，不以单个平台结果替代其他平台实机。

本轮实现按证据范围执行合同，保持公开 Computer → App / Window → Element API、协议 5 和统一读写主干。起点 HEAD 为 e6a1dcec94ffd29222940621f0a7842d1d725e8a；工作树包含其他既有变更，实际验收以各轮源码、已加载模块与驱动指纹为准，不以 HEAD 单独代表测试代码。

## 验证及边界

公共 Python · 窗口生命周期／成员证据分离，精确快照身份恢复；当前接收者专用查询和局部编辑语义检查 · 离线机制、公共 API 组合、失败传播、单次派发与防重放回归；macOS 真实操作链另列

macOS · 应用当前焦点、原生父链与原容器边界分离；当前源码独立驱动用于下面的 AppKit 操作 · 原生 fixture 10 项完整操作链、TextEdit 输入／保存／跨文档拒绝通过

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/evidence-boundary-20261021.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `2d0eae429e275821`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/archive/acceptance/2026-10/control/evidence-boundary-20261021.zh-CN.md)

[同月目录](INDEX.md)
