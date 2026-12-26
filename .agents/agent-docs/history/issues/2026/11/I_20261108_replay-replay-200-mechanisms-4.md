---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#4"]
---

# 重叠 AX 容器阻断 Chrome 标签组元素点击

200 项回放的历史复盘。按来源文件或批次日期登记。

AX 命中重叠辅助容器，元素点击零派发，同位置定向坐标触发折叠。

原任务三个效果判据均通过。Chrome 原生记录显示，SDK 第一次元素点击在准备阶段停止，随后模型用同一窗口的坐标点击成功折叠。整个执行有 17 次工具调用，含会话重置。其中 12 次原生写入都在本轮 Chrome 窗口族内，没有全局输入和置前。模型没有直接读取受保护的另一个 Chrome 实例

需核对系统根与应用根在同点的实际命中及相邻可操作标签。

来源 `cua_issues:historical/replay-200-mechanisms.md#4`。

[同月目录](INDEX.md)
