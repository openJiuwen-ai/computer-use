---
topics: ["target-binding"]
relations:
  related: ["I_20261028_src-calib-env-01-frozen-mcp-binding"]
sources: ["cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-5", "cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-27"]
---

# [macOS] 批次复盘 · 当前工具连接未绑定冻结运行包

2026-10-29 macOS 轮次的分期台账与当时的验收判断。

## 分期台账

状态 · 已验证解决，连接与实际项目 UI 操作均已核对。

状态依据 · stdio 客户端核对包内 Python/SDK/MCP/driver、SHA、exclusive，后续实际项目 UI 使用成立；Node REPL 与 runtimeDir 验证也通过。

余项 · 连接修复不关闭应用操作问题，不代表各任务都通过。

## 归因审核

类别 · 环境或参考工具

现象 · 旧MCP绑定主目录/shared而批次要求冻结exclusive

证据结论 · 独立标准stdio客户端路径/SHA/mode实际核对，旧shared未发UI

当时状态 · 连接已验证解决，原卡另记录UI核对范围

仍待验证 · 仅配置存在不是绑定验收；路径验证不等于任务通过

来源 `cua-dataset:reports/2026-10-29-macos-round/issues-current.json#records-5`、`cua-dataset:reports/2026-10-29-macos-round/attribution-audit.json#items-27`。

[相关 · CALIB-ENV-01：当前工具连接未绑定冻结运行包](I_20261028_src-calib-env-01-frozen-mcp-binding.md) · [同月目录](INDEX.md)
