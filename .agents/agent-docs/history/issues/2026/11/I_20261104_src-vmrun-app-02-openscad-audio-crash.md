---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-APP-02-openscad-audio-crash.md"]
---

# VMRUN-APP-02 OpenSCAD crash has audio main-thread stack

原始问题快照 `VMRUN-APP-02-openscad-audio-crash`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：应用或系统；归因证据：已确认。

原IPS faulting main thread是caulk/AudioConverter/AudioUnitInitialize→QtMultimedia音频初始化SIGILL，已定位应用依赖音频调用故障域；无AX动作栈，不支持fn48复杂度确定说法。


## 定位或复核

状态：待归因，环境/应用与项目机制未定；不是已证实复杂度/AX/功能键因果，未关闭。D15-045业务后续成功与该崩溃分开。

OpenSCAD2021.01，worker01，GPT-6.1Terra，5b13运行包。原首轮fn48渲染期间进程退出；后来重启并降fn16渲染导出成功，降低细分不是根因证明。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-APP-02-openscad-audio-crash.md`。

[同月目录](INDEX.md)
