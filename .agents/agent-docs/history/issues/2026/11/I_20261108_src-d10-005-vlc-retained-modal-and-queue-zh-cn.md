---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/replay-200-20261108/D10-005-vlc-retained-modal-and-queue.zh-CN.md"]
---

# D10-005 VLC 队列、模态保留与拖拽

原始问题快照 `D10-005-vlc-retained-modal-and-queue.zh-CN`。日期 2026-11-08 采用来源文件或批次日期。

## 来源所载现象

模型调用 8 使用已补充说明的 app.read(menu_path=['File'], window=1) 找到 Advanced Open File。关闭 Open Source 后，主窗三次定向点击在原生 begin 拒绝，无输入。重置会话后同一点成功。添加 B 的 Open File 关闭后，再次有两次同样拒绝和一次重置。第三次同类 Open File 被原生明确记为结束，下一次点击正常。

第一次添加 C 的实际列表为 A、C、B，定向拖拽虽派发仍未重排。模型仅移除本轮 C，选择 B 后重加 C，得到 A、B、C。拖拽的自动回包还有一份历史图，画布 1440×900，只有 42×14 的极低 alpha 残影，主窗未展开。同调用显式观察才显示正确当前队列。历史图标签和坐标不可用标记正确。不能以透明度阈值代替目标图层选择。


来源 `cua_issues:historical/source-records/replay-200-20261108/D10-005-vlc-retained-modal-and-queue.zh-CN.md`。

[同月目录](INDEX.md)
