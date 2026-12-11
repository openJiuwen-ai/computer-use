---
topics: ["window-observation", "build-runtime"]
sources: ["cua_issues:issues/CUA-0217/issue.md"]
---

# [macOS] 捕获末尾仍提交已退役原窗口截图

原问题号 `CUA-0217`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

可选 AX 读取后原窗口已退出完整 AXWindows，旧路径照常提交图片


## 原记录的归因与证据

原 AX 应用声明只在读取可选属性前检查，随后准确范围校验也无法认定原对象仍在


## 证据范围

实机窗口关闭竞态与正常最小化的同制品复验


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0217/issue.md`。

[同月目录](INDEX.md)
