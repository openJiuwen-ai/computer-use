---
topics: ["window-observation"]
relations:
  related: ["I_20261121_cua-0269-finder-open-menu-false-error"]
sources: ["cua_issues:issues/CUA-0268/issue.md"]
---

# [macOS] Finder 原菜单打开暂时越过用户普通窗

原问题号 `CUA-0268`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

普通右键或 AXShowMenu 使目标普通窗上浮，早版等待原生调用返回才归还


## 原记录的归因与证据

AXShowMenu 可挂起约 2 秒，真实菜单在挂起期已出现


## 证据范围

短时越位与约两秒原生返回仍存在


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0268/issue.md`。

[相关 · \[macOS\] Finder AXShowMenu 已打开原菜单却报可能执行错误](I_20261121_cua-0269-finder-open-menu-false-error.md) · [同月目录](INDEX.md)
