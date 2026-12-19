---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:issues/CUA-0236/issue.md"]
---

# [macOS] WebKit 左侧副屏负坐标使冷窗标题准备失效

原问题号 `CUA-0236`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

旧冷窗只见进程活动通知，原全选未完成，后续替换准备受影响

super+a 零业务键并报 pointer coordinates must be nonnegative。

合法的元素及窗口 ⌘A 都报 pointer coordinates must be nonnegative，按键未派发。


## 原记录的归因与证据

旧标题准备未保留有符号 Quartz 地址

已定位的全局有符号坐标被当图片或窗内坐标重新解析。


## 证据范围

严格附加尾窗未通过，须与已通过的公开调用边界区分


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0236/issue.md`。

[同月目录](INDEX.md)
