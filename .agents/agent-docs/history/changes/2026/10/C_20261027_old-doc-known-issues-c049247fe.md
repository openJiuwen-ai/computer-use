---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/status/known-issues.md@e4bb8a1943c3", "document-revision:e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38"]
---

# 已知问题

研发或验收记录。日期 2026-10-27 采用来源标明的日期。

2026-10-27 最新源码随机任务／应用调查，仅记录，未修复。 固定 916bed7 工作区实际源码及 f86a0b5d… 驱动，在 exclusive／assist1 的独立源码 MCP 中抽取三个本地 OSWorld 适配任务及 Preview、Chrome、Notes、LabPlot。新增 CONTROL-035／036／037、READ-016／017 五项 P2 候选，保留首次失败、恢复成本和待区分根因，未以恢复倒填原操作通过。Writer 转表和 Calc 排序恢复后内容保存正确；销售任务仅完成总额／环比和 Total 图，Growth 图未做；LabPlot 既存未保存工程仅观察。Codex主要作准备及独立核验，五项均无严格原子配对成功证据。

2026-10-27 CONTROL-034 后续：已复现的准备旧几何机制已修复，原任务实机通过。 最终 f86a0b5d… 在直接调用生产元素指针准备／派发的通用夹具中通过静止、移动原窗、移动原元素三组正确单击，以及原元素移除、另一窗口取得输入上下文两组正确拒绝；原对象之外没有误投，保护区保持。真实 Calc 从另一自有应用在前台的初态开始，一次原空B5替换约8.93秒、同原元素Return约1.00秒正确提交。原始北京时间09:58（日志01:58 UTC）那次B5日志未保留终检点／frame／否决原因，不能事后唯一认定也是该诱因，更不能归因外部争用；关闭所复现机制不表示所有未就绪情况均被消除。见机制复现、修复及最终实机。

## 机制与选择

状态：新源码 MCP 父／子进程范围已修复并实机复验，关闭该 IPC 重置机制的 P1。 私有长度前缀将128MiB逻辑消息上限与12MiB reader 水位分开，完整原生事实和诊断均保留；原生观察诊断使用同值快速编码，Pipeline 诊断有界合并写入，集合复制保留隔离合同。cc73e27b…／最终读取代码下，Code 首次有界树14.74秒返回56,513字符，既有1000节点上限、截断及续读没有扩大，同会话变量42和原 App 元素引用继续可用。真实子进程回归覆盖约28.9MiB诊断及后继调用，不把早期探针超时当性能基准。

原生64MiB响应经旧12MiB单行IPC发送导致的两次原失败仍见调查。显式父进程协议版本保留升级过渡：已加载旧父进程的新 worker 仍按 JSONL 正常运行，但该旧父进程仍有12MiB限制，须启动新 MCP 父进程才能取得大响应修复；不以普通兼容调用通过冒充 Code 大响应通过。原件 code-live-final.json、live-final/mcp-01.json／mcp-02.json 及兼容证据见修复复验。

原件 `cua-programmatic-toolkit:docs/status/known-issues.md@e4bb8a1943c3`。 版本 `e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38`。 内容摘要 `4afad8a66e436693`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38/docs/status/known-issues.md)

[同月目录](INDEX.md)
