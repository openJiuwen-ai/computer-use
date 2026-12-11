---
topics: ["project-evolution"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-PRE-02-first-namespace-json-import.md"]
---

# RUNNER-PRE-02：新会话脚本缺少json导入

原始问题快照 `RUNNER-PRE-02-first-namespace-json-import`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修正并离线验证，实际首次运行观察待验。

History01材料初稿首脚本复用了保存函数，却未导入json，新空namespace保存首个Desktop时会NameError。Root在GUI前审出；旧快照缺import产生真实red，新first显式import json后6项首读取／保存／错误关闭烟测通过。core／setup原22项验证保持。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-PRE-02-first-namespace-json-import.md`。

[同月目录](INDEX.md)
