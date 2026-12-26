---
topics: ["input-routing", "foreground"]
sources: ["cua-programmatic-toolkit:docs/input-focus-diagnostics.zh-CN.md", "document-revision:7258bb07a8e916dfd5d595d681b7f2cd2e6d831d"]
---

# 输入窗口焦点诊断

研发或验收记录。日期 2026-09-24 采用Git 提交日期。

这组日志用于受控复测：区分应用主窗口、键盘接收窗口和无障碍焦点的变化，定位“目标窗口准备失败”或“菜单未切换到目标文档”的原因。它不改变输入路线、窗口选择、等待时长或失败处理，也不会自行执行聚焦、点击或切换前台。

仅当后端驱动进程启动时的环境变量 COMPUTER_USE_DIAGNOSE_INPUT=1 才启用。其他值、空值和未设置均关闭。默认路径不增加原生 AX 查询；原有 inputWindow/verifyInputWindow 查询仍按原逻辑运行。

## 验证及边界

诊断通过现有原生日志通道输出，记录的 kind 为 input_window_resolution。SDK/MCP 会将它关联到调用的 requestId/traceId；MCP 返回的 _meta 中 logPath 指向该次会话的落盘日志。

stage：准备前、缓存核验、AXMain 写后、activation notification 后、窗口核验，以及原生菜单准备的对应阶段。写操作阶段附带该次原生调用的状态码。

原件涉及 显式启用、日志含义与边界、独立窗口探针。

原件 `cua-programmatic-toolkit:docs/input-focus-diagnostics.zh-CN.md`。 版本 `7258bb07a8e916dfd5d595d681b7f2cd2e6d831d`。 内容摘要 `173c17b374ce48b9`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/7258bb07a8e916dfd5d595d681b7f2cd2e6d831d/docs/input-focus-diagnostics.zh-CN.md)

[同月目录](INDEX.md)
