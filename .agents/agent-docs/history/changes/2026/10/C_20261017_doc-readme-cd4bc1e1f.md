---
topics: ["build-runtime"]
relations:
  related: ["I_20261017_cua-0009"]
sources: ["cua_issues:windows/issues/CUA-0009/evidence/20261017-163437-permissions/README.md"]
---

# 只读权限与桌面事实

研发或验收记录。日期 2026-10-17 采用来源标明的日期。

2026-10-17 Asia/Shanghai。首次采样 UTC 08:34:37，后续通过实际聊天 cua_toolkit listApps 启动正式连接，再采样真实 driver PIDs 25232 / 24740。

AccessProbe 只使用查询 API，没有注入、激活、权限提升、令牌调整、服务修改或桌面切换。正式连接 Python / module 路径仍指向固定 9133f9270670 非 editable 安装。采样结束后正式工具 reset。

原件 `cua_issues:windows/issues/CUA-0009/evidence/20261017-163437-permissions/README.md`。 内容摘要 `386e44f95478f798`。

[相关 · \[Windows\] 系统前台停在不可见 GameInputServiceWindow，激活被拒且桌面点击未产…](../../../issues/2026/10/I_20261017_cua-0009.md) · [同月目录](INDEX.md)
