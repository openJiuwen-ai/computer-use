---
topics: ["build-runtime", "architecture"]
sources: ["git:cua-programmatic-toolkit:87b107d11390b9c612f4db1772b002c84ee3453f", "git:cua-programmatic-toolkit:56b18e311048c4ea4b6cd9761ac40021123d0aaa", "git:cua-programmatic-toolkit:159a286dc64dbc6f9cf5f4bf4073884282a35a42"]
---

# 前身 · [v6][D1] Relocate shared native contracts queries and lifecycle services 等 3 项

2026-10-20 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `tests`、`src/computer_use`、`docs/status`、`setup.py`、`tests/integration`。

## [v6][D1] Relocate shared native contracts queries and lifecycle services

2026-10-20T12:10+08:00 · `87b107d11390b9c612f4db1772b002c84ee3453f`

源码或验证入口 `src/computer_use/mcp/server.py`、`src/computer_use/client/host.py`、`src/computer_use/diagnostics.py`、`src/computer_use/driver_exec.py` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/87b107d11390b9c612f4db1772b002c84ee3453f)

## [build] Prune retired modules from reused package output

2026-10-20T17:25+08:00 · `56b18e311048c4ea4b6cd9761ac40021123d0aaa`

源码或验证入口 `setup.py`、`tests/integration/test_package_cleanup.py`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/56b18e311048c4ea4b6cd9761ac40021123d0aaa)

## [dev] Enable VS Code navigation for mapped source packages

2026-10-20T19:59+08:00 · `159a286dc64dbc6f9cf5f4bf4073884282a35a42`

Generate editor-only package links from the setuptools package map and configure Pylance to use them. Document setup without changing editable installation or runtime imports.

源码或验证入口 `scripts/editor.py`、`.vscode/settings.json`、`docs/guides/development.md`。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/159a286dc64dbc6f9cf5f4bf4073884282a35a42)

[同月目录](INDEX.md)
