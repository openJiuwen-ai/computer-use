---
topics: ["window-observation", "build-runtime"]
sources: ["cua_issues:windows/issues/CUA-0055/issue.md"]
---

# [Windows] Windows 重复对象、RuntimeId 冲突和代理刷新混淆

原问题号 `CUA-0055`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-10-23。

## 现象与触发条件

有限缓存数组遇重复条目时丢后续健康项；同 RuntimeId 的对象也有绑定风险。


## 原记录的归因与证据

有限列表和 Walker 循环使用相同退出语义，身份键过度相信 RuntimeId。


## 证据范围

提供方不交付未实现化节点及 UIA Core 归一化部分异常仍有边界。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:windows/issues/CUA-0055/issue.md`。

[同月目录](INDEX.md)
