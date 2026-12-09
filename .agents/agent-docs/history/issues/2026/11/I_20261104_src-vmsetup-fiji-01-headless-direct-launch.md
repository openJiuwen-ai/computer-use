---
topics: ["build-runtime"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMSETUP-FIJI-01-headless-direct-launch.md"]
---

# VMSETUP-FIJI-01：直接启动 Fiji 进程退出成功但没有可用桌面实例

原始问题快照 `VMSETUP-FIJI-01-headless-direct-launch`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：正常LaunchServices桌面启动路径已验证；直接Popen的零退出码不表示图形就绪。关联 VMRUN-MENU-01，不改变原菜单引用问题的归属或结果。

2026-11-04 的独立开发验证中，在项目 MCP 环境中一次直接 Popen 得到新 PID38501。进程以 0 退出，但自有日志明确出现 AWT HeadlessException／非桌面会话信息。作者在核验新 JVM 实际 home、开始 GUI 操作前停止；原菜单和命令搜索输入均为零。退出码不能代替图形实例已启动的证据。


来源 `cua_issues:historical/source-records/cua-dataset/VMSETUP-FIJI-01-headless-direct-launch.md`。

[同月目录](INDEX.md)
