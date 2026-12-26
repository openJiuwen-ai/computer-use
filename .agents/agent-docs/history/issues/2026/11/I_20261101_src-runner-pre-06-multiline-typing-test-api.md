---
topics: ["verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/RUNNER-PRE-06-multiline-typing-test-api.md"]
---

# RUNNER-PRE-06：多行测试使用了单行 typeText 接口

原始问题快照 `RUNNER-PRE-06-multiline-typing-test-api`。日期 2026-11-01 采用原件引用的最早有日期批次。

## 来源所载现象

状态：已解决（模型／测试材料），正确 API 示例与文档已集成 e0f8288f，三项独立首效验证通过。

三层写入 TextEdit B 的目标正确：新 owned Untitled 富文本编辑区。材料把含换行的文字交给 Element.typeText／replace，三个调用均在公共 API 入口以 invalid_request、effect=none 拒绝。公开 typeText 合同接受单行，明确提示多行使用 paste、控制键使用 pressKey。


来源 `cua_issues:historical/source-records/cua-dataset/RUNNER-PRE-06-multiline-typing-test-api.md`。

[同月目录](INDEX.md)
