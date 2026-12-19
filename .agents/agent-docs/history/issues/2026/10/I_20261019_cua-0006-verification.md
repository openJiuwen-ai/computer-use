---
topics: ["foreground", "window-observation"]
relations:
  verifies: ["I_20261018_cua-0006"]
sources: ["cua_issues:issues/CUA-0006/verification.md"]
---

# [macOS] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界 · 复验

CUA-0006 的复验。编目日期 2026-10-19 采用来源标明的日期。

worker23875／driver23876、SHA75a1488e…：百度明确选择主窗，项目1100×700 PNG与Codex2200×1400原JPEG的窗口路径／根URL／布局对应；双方同样存在占位提示与像素分歧，未见项目独有旧图。Bili复用本批17:53 UTC原件，当前空字段／既有建议层对应。双方读取串行，Codex API 未提供 native CG ID／绘制时间，不冒充原子同刻采样或新三轮机制验收。

A 停止 GUI，root人工核图并核对48项源文件指纹。A索引引用的研究文档随后由root追加本轮结论，这一处文档指纹变化单独说明；原图／原树／A冻结索引未改。B复核当前观察代码仍保守表达，未新建修复。结论及剩余限制见续查结果和核验索引。

来源 `cua_issues:issues/CUA-0006/verification.md`。

[复验对象 · \[macOS\] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界](I_20261018_cua-0006.md) · [同月目录](INDEX.md)
