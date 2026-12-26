---
topics: ["project-evolution"]
sources: ["cua_issues:issues/CUA-0417/issue.md"]
---

# [macOS] FreeCAD 0.21.2 的 Path 随包 NumPy 无法加载

原问题号 `CUA-0417`。按来源明确的发现时间编入 2026-12-08。

发现批次 `2026-12-07-macos-random-100`。

关联任务 D15-005。

## 现象与触发条件

在已验证的 arm64 发布包打开原工程，加载 Path 工作台以建立型腔刀路初态。

工程可开，Path 尝试加载 NumPy 时动态加载器拒绝其依赖。

attempt-001 归档结果初态未成立，入口 public_sdk_scripted，驱动 SHA-256 61a1e7c12a03f76b4c4509288f8d3954f3aa8a13c9d3eafe5b60cec02aff2b6b，全局许可 false。 原轮控制记录


## 原记录的归因与证据

应用或平台约束。随包 libgfortran 带有重复 LC_RPATH，原生模块导入证据已保存。


截至原卡更新日 2026-12-08，状态为已结案。处置为非 SDK 原因。

原件 `cua_issues:issues/CUA-0417/issue.md`。

[同月目录](INDEX.md)
