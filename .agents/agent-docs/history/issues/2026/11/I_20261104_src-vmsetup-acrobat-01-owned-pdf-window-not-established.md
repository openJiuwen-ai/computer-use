---
topics: ["documentation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMSETUP-ACROBAT-01-owned-pdf-window-not-established.md"]
---

# VMSETUP-ACROBAT-01 — 新PDF文档窗口初态未成立

原始问题快照 `VMSETUP-ACROBAT-01-owned-pdf-window-not-established`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：环境前置；归因证据：部分确定。

新AcrobatPro open返回且finishedLaunching=true，但该PID仅零尺寸CG窗/AXWindows unavailable，尚无新PDF工作窗，原Reader操作core0。


## 定位或复核

状态：当前新owned启动未确证可观察文档窗；环境/应用原因未知，不是已证SDK观察或输入失败。

2026-11-04，01当前安装为Adobe Acrobat Pro26.002.22031（com.adobe.Acrobat.Pro），与ACROBAT-OBSERVE-01原Reader版本/mode不同。preflight没有AdobeGUI主进程，保护旧AdobeResourceSynchronizer1220及ARMDC1573/1574。仅一次正常LaunchServices明确此bundle与新合成两页PDF，open返回0/newPID55809/birth Nov4 07:23:47。默认profile未隔离，不声称应用自动偏好未改变。


来源 `cua_issues:historical/source-records/cua-dataset/VMSETUP-ACROBAT-01-owned-pdf-window-not-established.md`。

[同月目录](INDEX.md)
