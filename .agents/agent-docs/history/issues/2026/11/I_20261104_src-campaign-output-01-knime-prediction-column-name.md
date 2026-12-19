---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/CAMPAIGN-OUTPUT-01-knime-prediction-column-name.md"]
---

# CAMPAIGN-OUTPUT-01: D16-062 预测输出列名与公开要求不同

原始问题快照 `CAMPAIGN-OUTPUT-01-knime-prediction-column-name`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：模型与验收；归因证据：已确认。

公开要求Prediction(y)，实际沿用KNIME默认Prediction (y)，独立产物可直接对比，数值正确不满足列名字面合同；无证据SDK改写列名。


## 定位或复核

状态：已发现，待最终归因；不是已证明的 SDK 输入缺陷。

执行：development-64 / D16-062，GPT-6.1 Terra，worker01，6ed。公共派发 delivery_addendum 明确要求 fixtures/predictions.csv 的列为 x、y、Prediction(y)。实际封存文件列为 x、y、Prediction (y)，多一个空格；原流程沿用 KNIME 默认列名。四个测试集预测均正确，独立 RMSE=0、R²=1，原 Numeric Scorer 图也显示 R²=1。


来源 `cua_issues:historical/source-records/cua-dataset/CAMPAIGN-OUTPUT-01-knime-prediction-column-name.md`。

[同月目录](INDEX.md)
