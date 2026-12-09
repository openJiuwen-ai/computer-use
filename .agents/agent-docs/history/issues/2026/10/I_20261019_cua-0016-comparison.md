---
topics: ["window-observation"]
relations:
  follows: ["I_20261019_cua-0016-0289f7439"]
sources: ["cua_issues:windows/issues/CUA-0016/comparison.md"]
---

# [Windows] 富文本正文读取缺少原生行范围，无法辨别可见空白行 · 对照

CUA-0016 的对照。编目日期 2026-10-19 采用来源标明的日期。

2026-10-19，Asia/Shanghai。使用已安装 Computer Use 插件 26.1007.71326 的正式入口：node_repl 直接导入 @oai/sky。独立 helper 版本未核实，不把插件版本当作后端版本。按其 Skill、guidance 和 API 文档选择 list_apps() 实际返回的唯一 Outlook 主窗口；没有拼造窗口、元素索引或截图坐标。

Toolkit 候选为 C12-native-line-reading-20261019。先由标准源码 MCP 在唯一标记的新草稿中粘贴 CUA_C12_Outlook_COMPARE_1019\n\n末行 中文 😀\n。公开 Element.read 和原生字段均取得首行、独立空白范围、中文／emoji 末行三个范围；线性原文保持提供方的紧凑表示。随后 reset 并正常退出源码 MCP，确认驱动已退出，才启动 Codex 对照。两个客户端没有交叉使用引用。

Codex 的 get_window_state(include_screenshot=true, include_text=true) 用时约3343ms，返回一张截图和 accessibility=null；原始截图已人工观察，能看到同一标记、首行与末行之间的空白行。另一次纯文本请求 include_screenshot=false, include_text=true 用时约3075ms，仍为 accessibility=null。两次均无输入、激活、重试点击或草稿修改；这些时间不是性能基准。

来源 `cua_issues:windows/issues/CUA-0016/comparison.md`。

[原记录 · \[Windows\] 富文本正文读取缺少原生行范围，无法辨别可见空白行](I_20261019_cua-0016-0289f7439.md) · [同月目录](INDEX.md)
