---
topics: ["target-binding", "window-observation", "documentation"]
relations:
  follows: ["I_20261019_cua-0017"]
sources: ["cua_issues:windows/issues/CUA-0017/diagnosis.md"]
---

# [Windows] 首次读取可见 Chromium 正文只取得失效占位文档，未取得实际编辑器 · 定位

CUA-0017 的定位。编目日期 2026-10-19 采用来源登记日期。

工作区独立进程启动的页面实际有正文，完整窗口原图能看到 Rich body 的文字和空行。C9 的 019、020、025 读取只有外壳和失效占位文档；020 的截图点击能让正文出现光标，仍未让普通树自动补齐。

025 后独立原生 CUIAutomation8 客户端只调用 GetFocusedElement 并读取其名称、进程和 RuntimeId；没有 SetFocus、Value、TextRange、输入、选择或滚动。同一前台窗口保持不变。026 的普通 SDK 读取随后出现实际文档和 Rich body。原件、派生记录和探针在 清单 的 baseline 部分。

C10 的产品实现甚至不读取返回对象的名称、值或 RuntimeId，只执行查询并检查空结果，然后新建子项缓存。轮次 1、2、4 的全新浏览器进程、独立配置和重置 MCP 执行环境均在首次读取暴露正文；其后的定向替换、实际读回及原生按钮恢复均通过。

来源 `cua_issues:windows/issues/CUA-0017/diagnosis.md`。

[原记录 · \[Windows\] 首次读取可见 Chromium 正文只取得失效占位文档，未取得实际编辑器](I_20261019_cua-0017.md) · [同月目录](INDEX.md)
