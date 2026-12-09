---
topics: ["window-observation", "build-runtime", "performance"]
sources: ["cua_issues:historical/source-records/cua-dataset/RP-QGIS-SETUP-01-startup-read-deadline.md"]
---

# RP-QGIS-SETUP-01：QGIS 首次启动观察超时，随后实例可用

原始问题快照 `RP-QGIS-SETUP-01-startup-read-deadline`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待归因。归属：混合；归因证据：部分确定。

原30秒耗尽在launch_application execute12，尚未进surfaces/nodes/capture，排除展示阶段；unknown后会再launch状态丢失已独立修验，原演员并未重启。


## 定位或复核

当前记录：待归因，交 root 审阅；不作为 readyPhysical 测量失败，不改变 VMRUN-WRITE-10 最终状态。

2026-10-30，worker02、RP-QGIS-01。最终源 8137d9cf、driver 593b887c、3104 文件及指定环境在客体核验通过。client003 通过正常 computer.app("/Applications/QGIS-final-4_2_3.app").read(view="both",full=True) 首次启动观察；工具执行从 UTC 22:30:24.092 到 22:30:54.550，30458.345ms。


来源 `cua_issues:historical/source-records/cua-dataset/RP-QGIS-SETUP-01-startup-read-deadline.md`。

[同月目录](INDEX.md)
