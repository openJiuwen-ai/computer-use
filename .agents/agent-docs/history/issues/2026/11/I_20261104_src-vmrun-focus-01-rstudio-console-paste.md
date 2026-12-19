---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-FOCUS-01-rstudio-console-paste.md"]
---

# VMRUN-FOCUS-01：RStudio 已声明焦点的Console首次paste无可见效果

原始问题快照 `VMRUN-FOCUS-01-rstudio-console-paste`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：跨层兼容；归因证据：部分确定。

原Console paste向同target/window完整post，后台通知/AXMain后无代码，外部click后同paste可见；当前原Element在API内activate后首效，剪贴板恢复独立计。


## 定位或复核

状态：当前同义后台Console原Element.paste一次首效已验证，无新增SDK补丁；原49ec/012首次无效果原因仍待归因，不由当前正例关闭。与NativeSelectedText typeText原问题分开。

D16-010 development-15 / GPT-6.1 Terra /worker01/49ec。012对已观察且reported focus的Console文本元素paste，回执dispatched；013原文本和014实际图仍为空。015根据fresh截图先点击Console位置再paste，图像中代码可见；016 Return计算成功。额外点击/重贴的成本保留，不由最终PCA/power产物通过关闭。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-FOCUS-01-rstudio-console-paste.md`。

[同月目录](INDEX.md)
