---
topics: ["project-evolution"]
sources: ["cua_issues:linux/issues/CUA-0003/issue.md"]
---

# [Linux] 删除原选区后重采的 caret 让插入发生在末尾

原问题号 `CUA-0003`。按原卡所引最早有日期的来源文件；实际首次发生时间待考编入 2026-10-19。

## 现象与触发条件

QLineEdit 选择 left／right 中的 ／ 再输入 Z，得到 leftrightZ。


## 原记录的归因与证据

AT-SPI 删除选区可以改变 caret，旧实现以新 caret 覆盖原选区起点。


## 证据范围

最终整包未重复该现场操作。


截至原卡更新日 2026-11-26，状态为待复验。处置为原档尚未给出最终处置。

原件 `cua_issues:linux/issues/CUA-0003/issue.md`。

[同月目录](INDEX.md)
