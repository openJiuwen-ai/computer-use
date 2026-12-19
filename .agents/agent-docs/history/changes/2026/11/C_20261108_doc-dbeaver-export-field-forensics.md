---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D13-051/attempt-001/evidence/dbeaver-export-field-forensics.zh-CN.md"]
---

# D13-051 导出目录的聚焦与文字派发

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

本轮是 DBeaver 26.2.3 私有工作区，SDK 0d3b6d6e67fbe5437441b03bdf51ba18c168fe73，签名 driver SHA256 2168d4a5cf2110d7d2371e0876daa8a99faf68a9b267c64eec57102abe440c75，全局输入禁用。以下只分析 Export Output 页的目录与文件名，独立产物验收另记。

e37 / 37 · 同一 Element 执行 focus()、press_key("super+a")、paste(...)。第一条显示 verified，后二者显示 dispatched，剪贴板报告已恢复。写后树仍报告 Element 803 为焦点，选区仍 [0,0)。

## 机制与选择

Native scope 为 scope11，窗口 AX t602、CG 10621，目录 AXTextField t804、文件名 t801，presenter 和定向接收 PID 均为 57867。MCP 的 Window 10 和 Element 803 是公开编号。下列输入都使用该窗口，无全局注入。

e36。 req816 尚报告窗对象 t602。req824 在准备阶段向 t804 实际调用 AXFocused，返回成功。req825 已报告 t804，并认为所选键盘替换路线就绪。req827 发出 Cmd+A 的四个进程级事件 [12,10,11,12]，随后等待并始终未确认全选，因此只记录该选区命令的派发并以 partial 退出。没有发出替换文字，保护逻辑生效。

## 验证及边界

用同一版本、同一私有 DBeaver 的未提交导出向导独立重建初态。先比较原始字段的 AX focus 路线与同字段的截图内定向正文点击，分别只发一次同样的 Cmd+A。分别记录同一原始节点的窗口、值、焦点、AXSelectedText 原生状态和 UTF-16 范围，先不粘贴。两边都复核相邻字段未变并禁止全局输入。如果对照稳定，再从各自新鲜初态比较一次原始 Element.type_text(replace=True) 与一次仅在正确字段点击后的同一调用，最终用向导 Confirm 页独立核对同一值。

没有依据把 AXSelectedText 缺值当作普遍的写入门槛。只有实机对照证明原始字段存在可提前识别的具体准备不足，才考虑在全量替换的选区准备阶段局部补足一次同字段编辑焦点，并复核原对象和全选。现有作用域、其它输入路线和内容派发后的重放边界不需要变动。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D13-051/attempt-001/evidence/dbeaver-export-field-forensics.zh-CN.md`。 内容摘要 `3845620d7e064f06`。

[同月目录](INDEX.md)
