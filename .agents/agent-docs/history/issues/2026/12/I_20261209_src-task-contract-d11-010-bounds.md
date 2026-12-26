---
topics: ["input-routing", "window-observation", "architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D11-010-bounds.md"]
---

# TASK-CONTRACT-D11-010：月牙图标材料中的包围盒与输入几何不符

原始问题快照 `TASK-CONTRACT-D11-010-bounds`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已确认任务材料错误；本轮按原 instruction 与三项成功条件验收，未更改输入几何或任务源。

材料指定圆 A 中心 (100,100)、圆 B 中心 (160,100)，两者半径均为 80，却声称差集包围盒右界为 x=160。两圆交点的 x 坐标实际为 130；A 减 B 的理想右界也是 130。最终 SVG 与界面显示约 x=20..130，与该几何一致。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-CONTRACT-D11-010-bounds.md`。

[同月目录](INDEX.md)
