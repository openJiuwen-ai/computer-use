---
topics: ["foreground", "agent-integration"]
sources: ["cua_issues:historical/source-records/cua-dataset/CURA-OPEN-PANEL-COLD-COMMAND-01-host-focus-recipient.md"]
---

# CURA-OPEN-PANEL-COLD-COMMAND-01：冷原生面板的后台快捷键误用宿主焦点

原始问题快照 `CURA-OPEN-PANEL-COLD-COMMAND-01-host-focus-recipient`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

提交 9a76e05a 基于 Root18ba 的共用工厂，Root 已合入为 253d7ced。仅在原 Dialog/Sheet 的直接子中取已验证 native service 关系（上限16，不递归扫树）；作为 Window Command-key 的准备证据交回原 Gate，随后仍按真正焦点重新解析 endpoint。没有把内容节点作为键盘接收者，也没有改变菜单项、pointer 或 paste 路线。

四组原生机制（服务命令、clipboard准备、keyboard资源与transport）、55项架构检查、19项 Python 准备流程回归通过；一次组合构建/strict签名的 9bbd746c 驱动在 worker01 验证。f0667426e1d2/005 fresh后台File菜单，006 单次同原 Open File 项点击后新Window4仍后台；007 一次原 panel.pressKey("super+shift+g") 即打开GoToWindow5，008 小范围树和PNG确认效果。没有补点或重放快捷键。


来源 `cua_issues:historical/source-records/cua-dataset/CURA-OPEN-PANEL-COLD-COMMAND-01-host-focus-recipient.md`。

[同月目录](INDEX.md)
