---
topics: ["target-binding", "window-observation"]
sources: ["cua_issues:issues/CUA-0320/issue.md"]
---

# [macOS] 计算器两轮共享会话中模型沿用旧 App 编号或丢失 Python 变量

原问题号 `CUA-0320`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-25。

## 现象与触发条件

本地第一轮调用未导入的 Computer，第二轮两版局部变量不可用且各有一次旧 App 编号失败。


## 原记录的归因与证据

日志只证明变量和编号未能复用。命名空间预期是否跨轮持续需核对接口。


## 证据范围

隔离 Python 局部状态生命周期与 App 引用生命周期。


截至原卡更新日 2026-11-26，状态为定位中。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0320/issue.md`。

[同月目录](INDEX.md)
