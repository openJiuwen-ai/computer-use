---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE-READ-01-windowless-selector-expired.md"]
---

# DIVERSE-READ-01：发现流程在已知进程失效后仍发布旧运行实例

原始问题快照 `DIVERSE-READ-01-windowless-selector-expired`。日期 2026-10-28 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已修复待实机复验，机制／构建／新candidate封包通过，待实机复验；D01-002任务通过不关闭本问题。首次原根销毁保护及旧名称句柄拒绝均保留为正常边界，不计为缺陷。

关闭系统设置根窗口后，listApps 返回运行中的系统设置 id 6；随即 computer.app(6).read() 报 selector 无唯一匹配，再用名称读取报实例引用过期。均未派发动作。通过桌面苹果菜单重新打开设置，再用桌面观察的新实例完成任务。尚未确认是否为缓存或目录身份问题。


## 定位或复核

经协调者授权，当前工作树新增 instances/passes/classify_surface_failure.py 纯分类Pass及有类型 SurfaceFailureDecision。应用级surfaces的结构化stale_target且effect=none返回SELECTOR_REJECTED，仅从本次发现发布结果淘汰该确切selector；不再进入AX补查，不推断running=false，不按名称改绑安装／新进程。

没有增加RPC、末尾全目录复核或native字段。已安装项仅按原applications事实发布；真正仍运行但窗口less的应用保留应用级引用，仅root消失也不淘汰进程，旧root引用从不改绑。原名称缓存与windowlessApp键盘支持不混修。当前正式批次使用immutable包，未修改其源码、事件或证据。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE-READ-01-windowless-selector-expired.md`。

[同月目录](INDEX.md)
