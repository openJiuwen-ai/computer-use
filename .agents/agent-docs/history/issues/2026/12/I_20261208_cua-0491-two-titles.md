---
topics: ["input-routing"]
relations:
  follows: ["I_20261208_cua-0491"]
sources: ["cua_issues:issues/CUA-0491/two-titles.md"]
---

# [macOS] 指定 App 图点的显式全局点击多次在窗口准备后退出 · 后续记录

CUA-0491 的后续记录。编目日期 2026-12-08 采用来源标明的日期。

发现日期 2026-12-08，任务批次 os-omni-macos-2026-12-03。在独立 macOS 15.2 客体打开已保存的 TextEdit 文本与同版 OpenPhotoEdit，以另一应用占据系统前台。#18 保留 Escape 后点击原相对像素 (450, 10) 的顺序，#27 用原像素 (400, 15)。每次只调用一次公开 computer.click(target=app.point(...))。两次均只有一个已派发的全局尝试，原窗口成为正确系统前台的焦点窗口，TextEdit 文件内容保持原值。重建覆盖这两种标题栏状态。

两组准备、点击前后前台与焦点窗口、文件回读 · Photos 原点、反例与全部五次旧回执

来源 `cua_issues:issues/CUA-0491/two-titles.md`。

[原记录 · \[macOS\] 指定 App 图点的显式全局点击多次在窗口准备后退出](I_20261208_cua-0491.md) · [同月目录](INDEX.md)
