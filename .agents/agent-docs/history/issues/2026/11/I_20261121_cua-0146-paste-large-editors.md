---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:issues/CUA-0146/issue.md"]
---

# [macOS] 粘贴查找 64 项上限阻塞已指定或真正焦点编辑器

原问题号 `CUA-0146`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-11-21。

## 现象与触发条件

两公开粘贴均派发 Cmd+V，原选区不变、页面零 paste/input


## 原记录的归因与证据

以结果数量截断替代精确接收者资格


## 证据范围

完全遮挡 Electron，焦点在第 71 个输入框，选区 [2,6)，分别 Element.paste 与 App.paste


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:issues/CUA-0146/issue.md`。

[同月目录](INDEX.md)
