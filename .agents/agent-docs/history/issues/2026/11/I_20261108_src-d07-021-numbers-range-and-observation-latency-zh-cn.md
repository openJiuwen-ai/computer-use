---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D07-021-numbers-range-and-observation-latency.zh-CN.md"]
---

# D07-021 Numbers 选区、写后观察与图表

原始问题快照 `D07-021-numbers-range-and-observation-latency.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

原任务在 Worker01 用 4b313ac1123bba7a1463f857a8f7f83bea58b246、原提示与 600 秒预算完整重放。三个结果判据与操作范围均通过。模型超时退出，没有给出最终答复。超时前保存的独立归档已有正确图表和三个标题。三月点的 1500 由 B2:B7 有序引用和 B4 确定，未直接读取点标签。横轴直接观察到 A2、A3 两个引用标记，其余标记超出面板宽度，结合实际选区、六个类别、序列和表格给出完整结果判定。

定向拖拽 A1→B7 · 请求 56 的目标、鼠标按下、18 个采样点及释放正确，视觉上只有 B7 被选择。随后 Shift 方向键得到 14 个非空项、合计 8400，模型据此继续。 · 确认事件派发与 UI 效果有差距。尚需同初态人工或全局拖拽对照以查明接收链，不能据此更换通用优先级。


来源 `cua_issues:historical/source-records/replay-200-20261108/D07-021-numbers-range-and-observation-latency.zh-CN.md`。

[同月目录](INDEX.md)
