---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/d16-009-element-web-refusal/candidate-review.zh-CN.md"]
---

# D16-009 原始元素的 Web Unicode 拒绝诊断

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

D16-009 E6、D16-004 E3、D16-007 E3 在 RStudio Console 元素上返回通用的 “No confirmed route can perform this intent on the original target.”。三次匹配的窗口调用使用同一 Console 焦点，返回了 “Scoped Unicode typing could not verify the selected Web receiver's text interpreter.”。D16-009 E9 对源编辑器元素也返回通用拒绝。七次插入均在 native inputContext 检查后结束，插入阶段没有 execute。

基线均为源码 2e16a63e63132a6161b6178122d8c785a3e89403 和 driver SHA256 81a2989efb5ce4e0961b9131fa178e8eacc612b0162106de3a6509a1f9fd2af3。原生摘录 保存归档 SHA、成员、行号和检查序列。关键 inputContext 的原生请求号分别为 D16-009 104、132、180，D16-004 66、73，D16-007 44、73。

原件 `cua-docs:evidence/replay-200-20261108/catalog/d16-009-element-web-refusal/candidate-review.zh-CN.md`。 内容摘要 `c77a8676e24b4fd7`。

[同月目录](INDEX.md)
