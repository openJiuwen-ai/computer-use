---
topics: ["input-routing", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-03-github-add-menu-reference.md"]
---

# VMRUN-WRITE-03：GitHub Desktop新读File菜单项点击未确认，快捷键独立补救

原始问题快照 `VMRUN-WRITE-03-github-add-menu-reference`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已评估遗留（类别2，未修复）；已验证独立快捷键补救，原元素点击失败及准备阶段根因缺口保留。

worker01冻结ECC，mcp003 app.read(menuPath=["File"]) 返回Add Local Repository菜单项176；紧接mcp004 element176.click报“selected item is no longer confirmed within observed application menu”，effect possible。mcp005观察界面无打开，随后mcp006用菜单已显示的super+o打开对话框。原possible不改记none、不以快捷键成功关闭菜单引用/派发问题。


## 定位或复核

11个相关生产文件逐hash匹配cf6d冻结源，未改SDK。NativeMenuUnit已在入口用完整NativeMenuContext.confirms避免已确认receiver的重复document准备，不能以“加soleWindow”或直接AXPress作为新方案。fallback进入NativeFocusPipeline后先固定plan：selectWindow = !prepared ／／ focusedWindow!=target；

源控制流把变化区间进一步收窄：PrepareSyntheticApplication.afterSend与AXMain的beforeAction均调用同一target/within/modal boundary，AXMain确实发出说明这些检查在通知后、setter前通过；这是代码控制流推导，未记录的成功图不能补成完整receiver快照。异步通知延迟仍可能参与后续菜单变化，不能独归AXMain。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-WRITE-03-github-add-menu-reference.md`。

[同月目录](INDEX.md)
