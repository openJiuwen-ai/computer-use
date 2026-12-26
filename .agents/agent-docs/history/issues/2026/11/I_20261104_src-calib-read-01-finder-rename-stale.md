---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-READ-01-finder-rename-stale.md"]
---

# CALIB-READ-01 Finder 新建文件夹命名窗口失效

原始问题快照 `CALIB-READ-01-finder-rename-stale`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

Finder曾真实声明AXWindows/window59/nativeWindow=true，而同surface对象AXRole为TextField且AXWindow缺失；后续目录不再含旧surface，模型await错误延迟后才提交。现有事实不足以证明SDK错误退休或控件始终存活。


## 定位或复核

状态：待归因。D02-001 创建文件夹后，读取到的命名窗口在后续元素获取时已失效或读取提示 stale_target；重读确认文件夹仍为未命名后，使用 Return 重新进入命名。三次创建中观察到此现象。证据：runs/2026-10-28-macos-calibration-01/logs/project-mcp/mcp-transport-36564.jsonl。

原生证据与源码调查见 CALIB-STATE-01 调查附件。两编号指向同一现象，以本卡 CALIB-READ-01 为唯一状态追踪，仍待归因；附件保留原始取证细节，不另算问题。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-READ-01-finder-rename-stale.md`。

[同月目录](INDEX.md)
