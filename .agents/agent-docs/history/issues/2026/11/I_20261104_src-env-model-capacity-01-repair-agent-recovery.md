---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/ENV-MODEL-CAPACITY-01-repair-agent-recovery.md"]
---

# ENV-MODEL-CAPACITY-01：修复期间子代理遇到模型容量错误

原始问题快照 `ENV-MODEL-CAPACITY-01-repair-agent-recovery`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：模型服务；归因证据：已确认。

Selected model is at capacity由模型服务明确返回，影响Agent轮次而非SDK/应用输入；已按原模型接续且未重复已发输入。


## 定位或复核

归属：模型服务环境。状态：间歇发生、已恢复；非 SDK／应用输入缺陷。

2026-11-02 修复者与资源调度者数次收到 Selected model is at capacity，轮次结束。协调者按用户原模型和推理设置恢复，先核保存的请求、原始记录及 VM 所有权，再接续；已发送或可能发送的输入未重放。各受影响案例的 audit／validation 保留具体恢复阶段。


来源 `cua_issues:historical/source-records/cua-dataset/ENV-MODEL-CAPACITY-01-repair-agent-recovery.md`。

[同月目录](INDEX.md)
