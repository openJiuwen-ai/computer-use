---
topics: ["target-binding", "input-routing"]
relations:
  follows: ["I_20261207_2354_cua-0401-d13-029-toggle-press-false-refusal"]
sources: ["cua_issues:issues/CUA-0401/issue.md#L67"]
---

# [macOS] GitHub Desktop 的 1×1 差异复选框被普通点击误拒 · 调查与处置补记

原卡 `CUA-0401` 中的调查与处置，按各段落注明的日期依据编入 2026-12-08。

## 原版 GitHub Desktop 三次独立提交

按原卡更新日编目，段落未给出独立日期。

从发布方归档恢复 3.7.2 arm64，主程序 SHA-256 与签名 CDHash 和发现批次一致。对原两处差异文件，三个独立初态一次普通元素点击只取消第二处，再完成本地提交。三轮 Git 均读回提交只含第一处，第二处 line3-added 仍是未提交差异。另一次初次引导中没有出现添加本地仓库入口，未进入目标点击。保留原 100 题统计。 实机证据

原件 `cua_issues:issues/CUA-0401/issue.md#L67`。

[原记录 · \[macOS\] GitHub Desktop 的 1×1 差异复选框被普通点击误拒](I_20261207_2354_cua-0401-d13-029-toggle-press-false-refusal.md) · [同月目录](INDEX.md)
