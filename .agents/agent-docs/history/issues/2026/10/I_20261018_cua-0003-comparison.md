---
topics: ["project-evolution"]
relations:
  follows: ["I_20261017_cua-0003-14754120d"]
sources: ["cua_issues:windows/issues/CUA-0003/comparison.md"]
---

# [Windows] WinForms DateTimePicker 经托管 MSAA 代理声明可写，但日期替换正常返回而不改变日期 · 对照

CUA-0003 的对照。编目日期 2026-10-18 采用来源登记日期。

本轮使用既有 WinForms DateTimePicker（CustomFormat yyyy-MM-dd HH:mm）。原始 fixture 初值为 2026-10-20 14:00；Codex 先运行，本项目随后运行。项目版本固定 9133f9270670，Codex 插件 26.1007.71326；均为正式入口。

观察／操作 · Toolkit · Codex Computer Use

控件呈现 · Pane、replace-only、有日期 Value · Pane，不标 settable、不返回日期 Value

来源 `cua_issues:windows/issues/CUA-0003/comparison.md`。

[原记录 · \[Windows\] WinForms DateTimePicker 经托管 MSAA 代理声明可写，但日期替…](I_20261017_cua-0003-14754120d.md) · [同月目录](INDEX.md)
