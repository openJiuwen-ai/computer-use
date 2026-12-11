---
topics: ["window-observation"]
sources: ["cua_issues:shared/issues/CUA-0066/issue.md"]
---

# 孤立 UTF-16 单元可使整份无障碍观察失败

原问题号 `CUA-0066`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-20。

## 现象与触发条件

输入中出现未配对 UTF-16 surrogate，普通全树读取失败


## 原记录的归因与证据

公共端 Rust 与原 Python 兼容行为不一致


## 证据范围

当前构建状态需结合关联台账核对


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:shared/issues/CUA-0066/issue.md`。

[同月目录](INDEX.md)
