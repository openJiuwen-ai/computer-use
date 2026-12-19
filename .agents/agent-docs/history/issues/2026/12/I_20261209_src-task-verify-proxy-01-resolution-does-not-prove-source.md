---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/TASK-VERIFY-PROXY-01-resolution-does-not-prove-source.md"]
---

# TASK-VERIFY-PROXY-01：导出尺寸不能单独证明未使用代理

原始问题快照 `TASK-VERIFY-PROXY-01-resolution-does-not-prove-source`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：验收可辨别性限制已观察，待root处理；不修改原任务/grade，SDK或Shotcut生成故障未证。

development-99/D12-063原合同输入640×360，实际UI显示代理/预览360p配置；输出独立ffprobe为640×360。原criterion同时要求该尺寸与“未使用低分辨率代理”，verification主要检查导出分辨率。尺寸结果可证明尺寸子要求，但同尺寸代理、代理放大或未生成代理均可能得到相同尺寸，不能区分实际源路径。本例对应代理工件/路径及实际读取未证，不断言代理存在、不因工作快照缺代理文件硬判生成失败，也不无源码推定360p素材被应用跳过。


来源 `cua_issues:historical/source-records/cua-dataset/TASK-VERIFY-PROXY-01-resolution-does-not-prove-source.md`。

[同月目录](INDEX.md)
