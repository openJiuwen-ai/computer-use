---
topics: ["input-routing", "verification"]
sources: ["cua_issues:historical/source-records/cua-dataset/SDKTEST-KEYBOARD-01-c716-expectation-divergence.md"]
---

# SDKTEST-KEYBOARD-01：c716既有键盘测试预期分歧

原始问题快照 `SDKTEST-KEYBOARD-01-c716-expectation-divergence`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：已验证解决并合入 c39bd967。两处过时测试预期已按现有合同修正，生产源码不变。

2026-11-04 Dock修复宽回归4539项中，两条既有测试失败；随后将完整SDK src/ 从精确c7160651326c84569da34bb631264694765f0df2归档到独立临时目录并作为隔离包加载，使用未改动的测试/模拟driver分别重跑，二者均复现同一断言失败。没有真实GUI输入，没有修改测试期望或键盘机制。


## 定位或复核

修复者在独立工作树 codex/repair-keyboard-test-contract-20261104 基于精确 c716 复现两 fail，并核对公共选路、原生资格生产、最终派发及副作用边界，结论为两条旧测试预期未跟随既有合同变更：

55c8ca57 已允许明确 AXEnabled unsupported 的原生独立插入资格保持 UNKNOWN 后选择正文，仍拒绝普通 readiness、明确 disabled、noValue/失败/malformed；旧准备测试不应把携带 native insertion qualification 的分支一并拒绝。


来源 `cua_issues:historical/source-records/cua-dataset/SDKTEST-KEYBOARD-01-c716-expectation-divergence.md`。

[同月目录](INDEX.md)
