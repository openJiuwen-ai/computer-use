---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/CURA-OBSERVE-01-printer-choice-details.md"]
---

# CURA-OBSERVE-01 S3 radio choice and S5 details disagree

原始问题快照 `CURA-OBSERVE-01-printer-choice-details`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：跨层兼容；归因证据：已确认。

正确S3对象AXPress后原生AXValue从0变1/S5变0，名称与实际配置却仍S5，公共展示忠实；是AX动作/状态与应用业务消费不一致的已证边界，非SDK丢值或模型选错S3。


## 定位或复核

状态：待归因，未判模型/SDK/应用根因；业务结果单独评分。

D15-052，development-46，Cura5.13/worker01/GPT-6.1Terra/27f9。初次添加虚拟打印机时，S3 radio已显示selected，但详情及实际添加仍为S5；执行者随后用搜索S3使详情一致后重新添加。radio声明/详情/实际配置是不同事实，不能以单一selected当打印机已配置成功。root已独立看过相关封存UI；evidence/report.md、operations.json及agent/client原回执保留全过程。


来源 `cua_issues:historical/source-records/cua-dataset/CURA-OBSERVE-01-printer-choice-details.md`。

[同月目录](INDEX.md)
