---
topics: ["input-routing", "window-observation", "build-runtime"]
sources: ["cua_issues:windows/issues/CUA-0044/issue.md"]
---

# [Windows] Windows 从较深源码目录安装 wheel 超出 MAX_PATH

原问题号 `CUA-0044`。按原卡登记日，首次发生时间未单独标明编入 2026-11-26。

## 现象与触发条件

120 字符 checkout 中用 pip 安装可失败。


## 原记录的归因与证据

setuptools 在 wheel staging 复制整套驱动源码，叠加 Cargo 深目录。


## 证据范围

该验证限所列环境。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:windows/issues/CUA-0044/issue.md`。

[同月目录](INDEX.md)
