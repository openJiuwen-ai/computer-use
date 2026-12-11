---
topics: ["verification", "performance"]
sources: ["cua_issues:historical/source-records/cua-dataset/TEST-NATIVE-01-postcache-validation-adapter.md"]
---

# TEST-NATIVE-01：PostCache 原生回归的回调适配缺口

原始问题快照 `TEST-NATIVE-01-postcache-validation-adapter`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已修复并集成；作者与独立peer的PostCache实际组均通过，Root组合回归及构建签名通过。归属：项目开发验证，不是已确认应用输入故障；不计入23项已验证功能修复。

2026-10-31在Desktop key查询预算候选的相邻原生回归中，NativeDesktopPostCache测试将可调用Validation结构体直接传给async closure参数，Swift编译失败，涉及146/152和201/206附近的四处调用。原测试及Validation接口与0d3基线字节相同；未另行实跑0d3整组，因此不声称已观察到该版本的历史编译结果。


来源 `cua_issues:historical/source-records/cua-dataset/TEST-NATIVE-01-postcache-validation-adapter.md`。

[同月目录](INDEX.md)
