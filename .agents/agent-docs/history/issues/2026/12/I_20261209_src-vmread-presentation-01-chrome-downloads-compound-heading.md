---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMREAD-PRESENTATION-01-chrome-downloads-compound-heading.md"]
---

# VMREAD-PRESENTATION-01 — Chrome Downloads 标题分组丢失复合控件的真实引用

原始问题快照 `VMREAD-PRESENTATION-01-chrome-downloads-compound-heading`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

在 Chrome chrom[本机路径] 窗口执行 App.read() / App.read(view='both')，三次报告 ValueError: The interface layout lost a projected real reference。

D01-059 的 017 图片完整，1200×766 PNG 校验通过；图片不能证明树及其操作引用完整。原任务后续导航或完成不消除该展示失败。


## 定位或复核

410b6733已合入，root1780项展示/MCP回归（2647子测试）及428文档/架构检查通过；native297文件与b70相同。root独立核完整47831083B原raw SHA，确认首tree019/首both020无fallback且heading/Location/Change/两开关引用均在，实际查看020原PNG。主窗口129个projected sources完整；整次公开观察还含菜单/附属窗来源，elementRefs总数分别186/189，不能混用两种口径。

只关闭原可达展示引用丢失。Change021一次公开click仍被geometry守卫拒绝，409/411两次内部检查均零派发，chooser/Cancel未验收，另卡VMRUN-POINTER-01待归因。


来源 `cua_issues:historical/source-records/cua-dataset/VMREAD-PRESENTATION-01-chrome-downloads-compound-heading.md`。

[同月目录](INDEX.md)
