---
topics: ["window-observation"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#43"]
---

# QGIS Qt 无障碍缓存崩溃与 Identify Results 复现

200 项回放的历史复盘。按来源文件或批次日期登记。

报告的 QGIS Qt AX 崩溃与 Identify Results 操作链有独立日志和复验步骤。

此次双击命中右侧 Identify Results 的第一行粗体 ndvi。左侧 Layers 的同名图层，以及右侧已经选中的第二行 ndvi，都是不同对象。历史工具标题写着“打开图层属性”，实际派发目标由树、原生对象标识和点击位置共同确定。复现该崩溃时要保留右侧结果面板；仅打开左侧图层属性无法代表这条操作链。以下内容来自离线归档，尚未重放

D16-035 用原始两份图层，在历史实际相同的 QGIS 4.2.3 和 SDK 0780473 上复跑。模型启动连接计算后，自有 QGIS PID8874 退出。系统报告 SIGABRT，QMacAccessibilityElement initWithId:role: 因越界触发 NSRangeException，经 QCocoaAccessibility::notifyAccessibilityUpdate 和 QAccessibleTable。

崩溃堆栈已证实，SDK 单一调用与应用崩溃因果需独立复验。

来源 `cua_issues:historical/replay-200-mechanisms.md#43`。

[同月目录](INDEX.md)
