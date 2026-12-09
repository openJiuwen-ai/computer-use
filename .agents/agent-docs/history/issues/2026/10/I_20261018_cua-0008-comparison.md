---
topics: ["foreground", "window-observation", "performance"]
relations:
  follows: ["I_20261017_cua-0008"]
sources: ["cua_issues:windows/issues/CUA-0008/comparison.md"]
---

# [Windows] 前台准备失败与节点采集预算相加超过隔离超时，丢弃本可返回的部分无障碍树 · 对照

CUA-0008 的对照。编目日期 2026-10-18 采用来源登记日期。

测试日期：2026-10-17，Asia/Shanghai；Windows 11 10.0.26200。toolkit 正式 MCP、非 editable wheel 0.0.1、提交 9133f9270670e86e7d4e5df0f69547b68e7c81c8、exclusive。Codex Computer Use 插件 26.1007.71326，经 node_repl / @oai/sky，独立 helper 版本未知。桌面串行使用。未修改产品或系统服务。

全新 CuaCollectionVariant.exe，参数 list，同原始 120 行两列 ListView，guard=KEEP_UNCHANGED。toolkit 首次 App.read 的整次墙钟约 5.25 秒，返回有明确超时/未读说明的部分树，没有 Tree: unavailable；另做一次子树读取。该整次耗时不能直接等同原始隔离 worker 的单条命令耗时。

reset 后 Codex 对同一窗口 get_window_state(include_text=true, include_screenshot=true)，约 1052 ms 返回列表树。此处双方采集范围和字段不同，不据此直接作等量性能结论。Codex 点击当前观察的 ROW_002 index=13，实际选中 ROW_002；再 reset 切回 toolkit，新观察后点击 ROW_003 ref=6，实际选中 ROW_003。独立状态确认 guard 未变。

来源 `cua_issues:windows/issues/CUA-0008/comparison.md`。

[原记录 · \[Windows\] 前台准备失败与节点采集预算相加超过隔离超时，丢弃本可返回的部分无障碍树](I_20261017_cua-0008.md) · [同月目录](INDEX.md)
