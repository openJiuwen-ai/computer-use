---
topics: ["architecture"]
sources: ["cua_issues:historical/source-records/cua-dataset/VMRUN-CONTRACT-01-github-stash-branch-scope.md"]
---

# VMRUN-CONTRACT-01：GitHub Desktop 分支暂存范围与指定恢复顺序

原始问题快照 `VMRUN-CONTRACT-01-github-stash-branch-scope`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：应用与任务合同；归因证据：已确认。

GitHub Desktop暂存UI在main才有Restore，模型实际先main Restore再Bring changes到release；最终内容/stash正确与原指定release直接恢复顺序不同，非SDK改分支。


## 定位或复核

状态：任务流程合同/应用限制线索，待root最终判断；无SDK修复结论。

D13-028 / GPT-6.1 Terra / worker01 /49ec。原要求暂存、切release、恢复。实际GitHub Desktop的暂存入口只在原main显示，执行者返回main Restore，再选择Bring my changes to release。最终release未提交draft.txt与原种子逐字节相同，stash为空，四项结果标准有原AX与git证据；日常评分按最终功能结果pass，明确没有在release直接Restore，也不宣称原严格步骤原样完成。


来源 `cua_issues:historical/source-records/cua-dataset/VMRUN-CONTRACT-01-github-stash-branch-scope.md`。

[同月目录](INDEX.md)
