---
topics: ["target-binding", "window-observation", "documentation"]
relations:
  verifies: ["I_20261019_cua-0017"]
sources: ["cua_issues:windows/issues/CUA-0017/verification.md"]
---

# [Windows] 首次读取可见 Chromium 正文只取得失效占位文档，未取得实际编辑器 · 复验

CUA-0017 的复验。编目日期 2026-10-19 采用来源登记日期。

用户已授权本会话自行验收。272 个核心文件、6 个附加文件固定，三轮标准 MCP 实际各128模块及当前工作区驱动一致；源码入口直接运行，无插件更新／Codex 重启。全量回归已完成，本项 closed / fixed；整体尚未达到 GA。

原生 COM 单变量查询 · C9 普通树只有占位文档，独立 native8 焦点查询后重新读取出现正文；没有输入或焦点写入

C10 新进程 1、2、4 · 三次首次读到 Rich body；原生线性值26 UTF-16单元；中文／emoji 替换及按钮恢复均实测完成；首次读取约4.172、4.203、4.968秒

来源 `cua_issues:windows/issues/CUA-0017/verification.md`。

[复验对象 · \[Windows\] 首次读取可见 Chromium 正文只取得失效占位文档，未取得实际编辑器](I_20261019_cua-0017.md) · [同月目录](INDEX.md)
