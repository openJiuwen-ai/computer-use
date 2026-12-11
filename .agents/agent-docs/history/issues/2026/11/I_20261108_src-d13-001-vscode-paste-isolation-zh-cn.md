---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D13-001-vscode-paste-isolation.zh-CN.md"]
---

# D13-001 编辑器元素与窗口粘贴对照

原始问题快照 `D13-001-vscode-paste-isolation.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

原任务在 97bd5324e17e1fa0582d0e636e8454fca6d58b6f 上执行。原生日志第 422 行的请求 11 返回 35cy18j9cv5lj:t30，是已启用并聚焦的 AXTextArea，描述为 main.py，AXValue 与 137 字节原始文件相同，归属窗口 t1。模型选择无障碍提示中的 No 后，第 699 行请求 36 的焦点 35cy18j9cv5lj:t377 仍报告 AXTextArea、聚焦及相同窗口，但变成说明编辑器不可访问的占位节点，AXValue 为空。请求 103 的零派发失败发生在该占位状态，且意图是 App.type_text。

两个公开的 paste 接口都选 clipboard_paste 或相关接收者准备，最终使用同一剪贴板事务和进程定向 Cmd+V。窗口调用绑定的 node 为空，使用原窗口范围和初始已确认的实际焦点。元素调用还要证明当前接收者是原元素或已有明确资格的关联编辑器。两者均不需要把多光标折叠为一个 AX range，也不走 AXSelectedText。非空键入和替换另外有 Unicode 文本解释端点要求。 公开接口 · 粘贴候选筛选 · 接收者判断 · 粘贴派发


来源 `cua_issues:historical/source-records/replay-200-20261108/D13-001-vscode-paste-isolation.zh-CN.md`。

[同月目录](INDEX.md)
