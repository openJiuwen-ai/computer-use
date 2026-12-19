---
topics: ["architecture"]
relations:
  revises: ["I_20261209_src-task-contract-d11-004"]
sources: ["cua-dataset:issues/TASK-CONTRACT-D11-004.md"]
---

# TASK-CONTRACT-D11-004：RGB转换与CMYK软打样合同混用

原件后续版本 `TASK-CONTRACT-D11-004`。日期 2026-12-08 采用来源标明的日期。

## 来源所载现象

状态：待解决（任务合同／fixture／验证）；本轮仅离线复核，未执行本任务，不声称SDK或应用已失败。

具体冲突：官方2.10文档说明RGB工作空间与CMYK打印soft-proof。把RGB图转为CMYK输出profile并JPEG保留CMYK profile，不等于soft-proof模拟；当前合同混用两者。颜色变化也不必每个中心像素可见。


来源 `cua-dataset:issues/TASK-CONTRACT-D11-004.md`。

[此前记录 · TASK-CONTRACT-D11-004：RGB转换与CMYK软打样合同混用](I_20261209_src-task-contract-d11-004.md) · [同月目录](INDEX.md)
