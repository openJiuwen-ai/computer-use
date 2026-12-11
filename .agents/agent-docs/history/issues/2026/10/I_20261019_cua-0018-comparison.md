---
topics: ["window-observation", "performance"]
relations:
  follows: ["I_20261019_cua-0018"]
sources: ["cua_issues:windows/issues/CUA-0018/comparison.md"]
---

# [Windows] 全桌面 UIA 目录补充超时后，已选窗口本次读取没有无障碍根 · 对照

CUA-0018 的对照。编目日期 2026-10-19 采用来源登记日期。

实际入口：已安装的 Computer Use 插件 26.1007.71326，node_repl 直接导入 @oai/sky；按其 Skill 和 guidance 选择返回的自有窗口对象，没有启动自定义 helper 客户端。独立 helper 的版本未查到，不推断为插件版本。与 Toolkit 串行运行，源码 MCP 已 reset 并退出，没有跨用窗口对象、元素索引或截图。

相同的两个最小原生窗口：慢目录窗口已 arm，健康目标的编辑器初始内容为 CUA healthy content 中文 😀，旁边只读控件为 KEEP_UNCHANGED。sky.list_apps() 发现两个窗口，约2636ms；选择其返回的健康窗口后，get_window_state(include_text=true, include_screenshot=false) 在789ms内给出完整编辑器文字及 Guard field。仅读取，没有输入或激活。

慢提供方的日志显示本次没有进入被延迟的 NativeWindowHandle 属性。因此，此样本证明 Codex 在这一布置下可发现并读取正常目标；它没有触发 Toolkit C10 的全桌面属性阻塞，不能标成“同一超时故障已经恢复”，也不能据此反推它的后端隔离实现。上述两个时间对应不同操作，不作为性能基准。

来源 `cua_issues:windows/issues/CUA-0018/comparison.md`。

[原记录 · \[Windows\] 全桌面 UIA 目录补充超时后，已选窗口本次读取没有无障碍根](I_20261019_cua-0018.md) · [同月目录](INDEX.md)
