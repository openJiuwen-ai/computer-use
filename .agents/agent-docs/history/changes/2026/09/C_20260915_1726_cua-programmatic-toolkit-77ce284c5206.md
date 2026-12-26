---
topics: ["input-routing", "agent-integration", "build-runtime", "foreground", "window-observation"]
sources: ["git:cua-programmatic-toolkit:77ce284c52068cba193819f5c7201ac09b6e1e1e", "git:cua-programmatic-toolkit:7f41918eac2b5ecf623dd30af8793dcc2dc3e802"]
---

# [Windows] 前身 · [agent] Add one-click local ReAct startup 等 2 项

2026-09-15 的前身远端分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

涉及模块 `tools`、`src/backends`、`src/tests`、`docs`、`README.md`。

## [agent] Add one-click local ReAct startup

2026-09-15T17:26+08:00 · `77ce284c52068cba193819f5c7201ac09b6e1e1e`

Default omitted MCP settings to the local backend using discovered paths. Add a macOS double-click launcher that prepares dependencies, creates model configuration, builds the driver and checks permissions.

源码或验证入口 `README.md`、`tools/react_demo/README.md`、`tools/react_demo/agent.mjs`、`tools/react_demo/index.mjs` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/77ce284c52068cba193819f5c7201ac09b6e1e1e)

## [agent] Route shared input to observed background windows

2026-09-15T22:11+08:00 · `7f41918eac2b5ecf623dd30af8793dcc2dc3e802`

Default the local ReAct connection to shared mode. Bind mouse and keyboard events to the observed process/window, prepare AppKit input without global activation, use verified pointer geometry for editors and deliver shortcuts through the responder ch…
Reject LibreOffice background mouse events because its macOS VCL reads the physical cursor; use native editor focus and keyboard instead. Record failed approaches, first-launch limitations and pending WPS acceptance.

源码或验证入口 `src/mcp/index.ts`、`src/tests/desktop.ts`、`docs/computer-use-api.d.ts`、`src/tests/desktop-pointer.ts` 等。

[查看差异](https://gitcode.com/xutuo/cua-programmatic-toolkit/commit/7f41918eac2b5ecf623dd30af8793dcc2dc3e802)

[同月目录](INDEX.md)
