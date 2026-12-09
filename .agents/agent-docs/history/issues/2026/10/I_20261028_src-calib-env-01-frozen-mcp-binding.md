---
topics: ["target-binding"]
sources: ["cua_issues:historical/source-records/cua-dataset/CALIB-ENV-01-frozen-mcp-binding.md"]
---

# CALIB-ENV-01：当前工具连接未绑定冻结运行包

原始问题快照 `CALIB-ENV-01-frozen-mcp-binding`。日期 2026-10-28 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已验证解决，连接与实际项目 UI 操作均已核对。

归属：运行环境／MCP 连接。


## 定位或复核

客户端现支持显式 runtimeDir，默认基线与导出常量兼容；根据所选包 runtime.json.driver_sha256核对实际driver，并拒绝包外真实driver路径。未修改基线。离线Node验证默认initialize/listtools通过，错误SHA与包外driver均在启动server前被拒绝；测试server已close，未GUI/Node REPL操作。证据 runs/2026-10-28-macos-calibration-01/control/mcp-client-options-check/verification.json。使用见 指南。

独立 Terra 执行者已通过此冻结 MCP 连接实际执行 D02-001、D02-003、D02-006。各会话打印的实际 SDK／Python 路径与 exclusive 模式正确，原生日志保留实际路线；D02-001 和 D02-006 的任务产物／界面已由协调者独立核对。D02-003 的菜单状态问题仍由 CALIB-WRITE-02 跟踪，连接修复不表示各应用操作问题均已解决。


来源 `cua_issues:historical/source-records/cua-dataset/CALIB-ENV-01-frozen-mcp-binding.md`。

[同月目录](INDEX.md)
