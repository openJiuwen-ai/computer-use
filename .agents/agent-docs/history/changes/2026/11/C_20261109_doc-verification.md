---
topics: ["window-observation", "verification", "performance"]
sources: ["cua-docs:evidence/read-performance-20261109/verification.zh-CN.md"]
---

# Read 性能与逐步等价验证

研发或验收记录。日期 2026-11-09 采用来源文件或批次日期。

分组记录同一已运行的飞书主窗树和局部菜单。每组 3 次预热，随后至少 20 次。局部菜单显式用 window=0，预先在同一会话执行一次主窗读以取得实际窗口引用，预检不计入样本。

每次分别取 App.read() 的单调时钟墙钟时间，以及同一进程、同一时段内的 AX 读取系统调用时间。计入属性、属性批次、子元素数量与范围、动作名称与描述、属性可写性、参数化读取和命中查询等系统读取 API。PID 读取和 AX 消息超时设置单列。嵌套调用只计最外层，同一 read 内检测到跨线程重叠、进程换代或缺失树时拒绝计入。

## 验证及边界

场景 · 预热后样本 · read P50 / P95 · 纯 AX P50 / P95 · 非 AX P50 / P95 · 非 AX 占比 P95 · 实际交付或首次取文本 P95

阶段版 MCP 主窗，582 节点 · 20 · 3,045.8 / 3,440.9 ms · 390.1 / 439.1 ms · 2,647.0 / 2,901.8 ms · 87.76% · 3,556.0 ms

原件涉及 计量方法、固定输入等价。

原件 `cua-docs:evidence/read-performance-20261109/verification.zh-CN.md`。 内容摘要 `bd4eecfe91855a23`。

[同月目录](INDEX.md)
