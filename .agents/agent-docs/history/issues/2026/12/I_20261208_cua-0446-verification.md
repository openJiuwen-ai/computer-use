---
topics: ["verification"]
relations:
  verifies: ["I_20261208_0646_cua-0446-d16-051-paraview-reference-uint8-overflow"]
sources: ["cua_issues:issues/CUA-0446/verification.md"]
---

# [macOS] ParaView 参考表达式在 uint8 上计算平方发生溢出 · 复验

CUA-0446 的复验。编目日期 2026-12-08 采用来源标明的日期。

原参考脚本直接对 uint8 做乘法。原料 20 和 180 都溢出为 144，16,384 个值全部与整数平方不同。参考步骤现将输入转换为 uint32 后平方，预期值和实际值逐项一致，范围为 400–32,400。 修复前 · 修复后

D16-051 的源文件、JSONL、CSV 和查看器中的对应参考步骤一致。数据集源任务校验通过。全库旧导出在其它记录上存在独立差异，本次只同步该任务及相关摘要。实际 VTI 的全量读回沿用原任务的 uint32 配对证据。 源任务 · 原实机验证 · 文件指纹

来源 `cua_issues:issues/CUA-0446/verification.md`。

[复验对象 · \[macOS\] ParaView 参考表达式在 uint8 上计算平方发生溢出](I_20261208_0646_cua-0446-d16-051-paraview-reference-uint8-overflow.md) · [同月目录](INDEX.md)
