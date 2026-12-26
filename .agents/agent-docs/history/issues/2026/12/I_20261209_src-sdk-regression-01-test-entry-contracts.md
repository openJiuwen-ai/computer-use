---
topics: ["input-routing", "verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/SDK-REGRESSION-01-test-entry-contracts.md"]
---

# SDK-REGRESSION-01：根测试发现的兄弟导入错误与固定根键盘旧断言

原始问题快照 `SDK-REGRESSION-01-test-entry-contracts`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：已验证解决；测试入口和旧键盘断言已修正，实际集成版本全套回归通过。

协调者在 [本机路径] 执行 uv run python -m unittest discover -s tests -v：4,082 项，125 项跳过，1 个断言失败、3 个模块导入错误。原始日志为该树 .artifacts/vm-evolution-20261029/python-tests.log。


## 定位或复核

证据目录为数据集内 workspaces/repairs/vm-20261029/regression-contracts-evidence/，每个入口都保留完整日志及命令、退出码记录。结构化结果为 workspaces/repairs/vm-20261029/regression-result.json。

根发现 test_native_client.py · 37 项，1 fail · 38 项，全通过，含三个拒绝 subtests


来源 `cua_issues:historical/source-records/cua-dataset/SDK-REGRESSION-01-test-entry-contracts.md`。

[同月目录](INDEX.md)
