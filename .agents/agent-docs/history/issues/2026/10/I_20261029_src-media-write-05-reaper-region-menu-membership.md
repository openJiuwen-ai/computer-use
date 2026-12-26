---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/MEDIA-WRITE-05-reaper-region-menu-membership.md"]
---

# MEDIA-WRITE-05：Edit Region菜单元素点击被成员归属检查拒绝，另用桌面坐标恢复

原始问题快照 `MEDIA-WRITE-05-reaper-region-menu-membership`。日期 2026-10-29 采用原件引用的最早有日期批次。

## 来源所载现象

公开调用await (await r15.element(138)).click()在原请求id10被拒：native target's current window membership is unavailable；明确no action dispatched。随后独立id12调用computer.click(at=(460,149))，listApps观测到REAPER — Edit Region；独立审阅认定该恢复打开对话框。


## 定位或复核

历史首次失败的归属证据缺失已定位到反向窗口发现与精确前向附着证明的衔接；本轮补修并完成原元素单次AXPress实机验证。实际nil-membership分支未直接记录，分支级因果结论保留边界；任务最终通过本身不能反推原元素点击有效。

任务最终通过仅证明产物满足原合同，不清除原操作偏差及补救成本。


来源 `cua_issues:historical/source-records/cua-dataset/MEDIA-WRITE-05-reaper-region-menu-membership.md`。

[同月目录](INDEX.md)
