---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D03-069-zotero-picker-ax-focus-coverage.zh-CN.md"]
---

# D03-069 文件选择器深层可见列覆盖

原始问题快照 `D03-069-zotero-picker-ax-focus-coverage.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

已确认的是读取覆盖缺口。 Worker01 的自有 Zotero 资料库中，Go to 路径框的定向 Return 已退出路径框，文件选择器实际选中了蓝色 three-local-items.ris，右侧显示 350 bytes，Open 已启用。元素定向、目录路径尝试和新 SDK 连接的三张截图逐字节相同，SHA-256 为 583930c0012216db31e4d4d60d51d576b3b4804e4c09e71648e0e9e7dbef071a。测试脚本用全窗 AX 文本中的 selected 行作为执行门槛，读不到行就触发断言，几轮都还未派发 Open。真实选区保持，可见画面和当前窗口入口均可用。

同一当前任务中，一次树确实完整到达文件行。 zotero-exact-ris-picked.json 的 content[7] 显示 browser 130 的最后一个中间列 209 包含 bibliography-draft 与选中的 RIS 657，下一列 211 是预览。之后元素定向运行的 content[13] 仍有 Where: work 和可用 Open 397，browser 84 却在左侧列 86 的深层节点 242 附近开始属性超时。


来源 `cua_issues:historical/source-records/replay-200-20261108/D03-069-zotero-picker-ax-focus-coverage.zh-CN.md`。

[同月目录](INDEX.md)
