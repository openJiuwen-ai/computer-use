---
topics: ["build-runtime"]
sources: ["cua_issues:linux/issues/CUA-0018/issue.md"]
---

# [Linux] 无可用图形会话的 Linux 安装缺少准确诊断

原问题号 `CUA-0018`。按原卡登记日，首次发生时间未单独标明编入 2026-11-26。

## 现象与触发条件

存在图形环境变量但 X11／Wayland 无可用连接时，早期安装验收无法解释后端状态。


## 原记录的归因与证据

环境变量不足以证明桌面可连接，混合环境单边探查不足。


## 证据范围

图形平台验收范围跟随各发行版。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:linux/issues/CUA-0018/issue.md`。

[同月目录](INDEX.md)
