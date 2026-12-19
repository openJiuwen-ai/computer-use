---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:issues/CUA-0128/issue.md"]
---

# [macOS] 从公开读取到原生选路期间关闭按钮换绑仍向旧按钮发请求

原问题号 `CUA-0128`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

关闭关系从 A 改成 B 后旧版仍向 A 派发。


## 原记录的归因与证据

原生选路未核对原窗当前关系，派发前校验太晚。


## 证据范围

独立固定版本及不同标准文档形态。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0128/issue.md`。

[同月目录](INDEX.md)
