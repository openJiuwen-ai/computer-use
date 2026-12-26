---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/PRUSA-WIZARD-CLICK-01-directed-sidebar-no-navigation.md"]
---

# PRUSA-WIZARD-CLICK-01 — Assistant 侧栏定向坐标点击已派发但不导航

原始问题快照 `PRUSA-WIZARD-CLICK-01-directed-sidebar-no-navigation`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：跨层兼容；归因证据：已确认。

合法Assistant侧栏同点App定向完整派发无导航；从窗外HID或已修tracking-entry的窗内HID均首效，官方侧栏有点击语义。确认定向hover/结构进入与消费者兼容缺口，HID子路线已修不等于App路线已修。


## 定位或复核

状态：原 App 定向路线未修复；已证从窗外进入的独立 Computer/HID 首效可绕行。与 PRUSA-STATE-01 原 Wizard029 的 begin/modal 复核拒绝分开，本卡只记录当前已真正派发的消费缺口。

当前 Rootcac590/driverce5d，PrusaSlicer2.9.6。全新 owned 进程75896，复用本轮独立 datadir，正常空 Main→Configuration Assistant 入口一次。让同一资源准备流程继续约95.606秒后自然出现 Configuration update，正常 No 拒绝安装，fresh 新 Assistant369/publicWindow5/native57 为 modal Welcome。未 Next/login/Install/Finish。


来源 `cua_issues:historical/source-records/cua-dataset/PRUSA-WIZARD-CLICK-01-directed-sidebar-no-navigation.md`。

[同月目录](INDEX.md)
