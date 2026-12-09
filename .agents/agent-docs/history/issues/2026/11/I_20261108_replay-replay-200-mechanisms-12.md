---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/replay-200-mechanisms.md#12"]
---

# VLC 历史模态保留反复阻断队列窗口输入

200 项回放的历史复盘。按来源文件或批次日期登记。

旧模态的保留令右击多次零派发，重置后可继续。

97bd532 实机重放冻结任务。独立终态两次读到同一自有 Track-A 文件、05:53→05:58 以及索引 0/1/2 的 Track-A、Track-B、Track-C。原生 25 次执行，无全局输入，无暂停、跳转、重播或中途换曲证据。结果判据通过。准备侧遗漏已出现在目录里的 VLC 自动检查更新提示，模型处理了该提示，并用 Python 直接列过一次自有素材目录，超出仅通过 VLC 改队列的范围。严格范围和整体评分失败。更新偏好是否持久改变未核实。

AppKit 证实活动隐藏模态与结束模态的外观可相同，VLC 同刻生命周期待证。

来源 `cua_issues:historical/replay-200-mechanisms.md#12`。

[同月目录](INDEX.md)
