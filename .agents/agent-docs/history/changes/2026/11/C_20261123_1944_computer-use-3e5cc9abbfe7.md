---
topics: ["window-observation", "architecture"]
sources: ["git:computer-use:3e5cc9abbfe7ded6070f79d4d3c7cea280833385"]
---

# SDK · Merge public main into the AX rendering pipeline

2026-11-23 的个人仓分支可达。按同日、记录类型和主题收录。下列每个提交可直接定位其代码与测试。

## Merge public main into the AX rendering pipeline

2026-11-23T19:44+08:00 · `3e5cc9abbfe7ded6070f79d4d3c7cea280833385`

Preserve confirmed empty-relation compression and upstream coverage checks. The renderer already omits unchanged partial nodes from delta context across platforms, so the Windows-only override of the removed context flag is redundant.

[查看差异](https://gitcode.com/xutuo/computer-use/commit/3e5cc9abbfe7ded6070f79d4d3c7cea280833385)

[同月目录](INDEX.md)
