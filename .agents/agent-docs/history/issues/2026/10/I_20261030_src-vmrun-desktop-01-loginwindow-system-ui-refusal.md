---
topics: ["window-observation"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-DESKTOP-01-loginwindow-system-ui-refusal.md"]
---

# VMRUN-DESKTOP-01：loginwindow 拥有的正常系统确认 UI 被桌面 guard 拒绝

原始问题快照 `VMRUN-DESKTOP-01-loginwindow-system-ui-refusal`。日期 2026-10-30 采用原件引用的最早有日期批次。

## 来源所载现象

协调者交付的案例事实：在正常桌面完成 Preview 高亮后打开 Force Quit，点击 Force Quit 后系统确认可见。正确确认元素 32 被 SDK 拒绝，回执 desktop unavailable: login window is in the foreground、effect=none，确认窗口仍在。不得由此称桌面已锁，也不以任务后续恢复覆盖原拒绝。


## 定位或复核

两处生产原样 gate 红测保留原核心断言后转绿。10 个 native 机制组和 35 项结构/接线检查通过；最终包含实际 desktop unit 的 before/middle 会话变化、partial paired release/noReplay 和观察入口。没有执行真实锁屏、权限变更或 GUI 操作，没有构建/部署运行包。

详细候选与最终验证见 v2 交付。v1 设计审阅 保留行为修改前状态与官方/成熟实现依据，红测输出 保留原失败。实际 macOS 26.5.2 typed 字段和同候选首次操作效果仍待 worker-02 指定运行包复验；不得把原索引无 typed 字段等同于读到 private key absent。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-DESKTOP-01-loginwindow-system-ui-refusal.md`。

[同月目录](INDEX.md)
