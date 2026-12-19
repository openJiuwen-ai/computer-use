---
topics: ["input-routing", "preview"]
sources: ["cua_issues:historical/source-records/cua-dataset/HOLDOUT04-WRITE-01-preview-rectangle-drag.md"]
---

# HOLDOUT04-WRITE-01 Preview 框选拖动未建立

原始问题快照 `HOLDOUT04-WRITE-01-preview-rectangle-drag`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

修复者在本轮隔离澄清前读取了原 setup／observations，并将原 scan.pdf 复制为新文稿；仅执行 Markup 与矩形工具初态操作，原拖动核心 0 次。复制文稿已正常关闭，setup-only 日志独立封存（15,700,639 bytes，SHA256 246da08c6d8d1782dc96d88f165d828afe0ef9a1e86f7cbfba7af8b145e68c1b）。该组既不计原评估通过，也不计独立开发场景。未改原 split、旧失败、评分、参考或运行包。

后续开发 PDF 从独立 literal vector／text 从零生成，995 bytes，SHA256 f8ce631d52329a8f6dff33d2ef82ff39ec8c2b47eac9143c3597d8ca15438c49，坐标仅由其新观察确定。新场景结果不能归为原 holdout 任务通过。


## 定位或复核

状态：待归因。原 D03-053 已暴露给修复者，保留原始 holdout split 与旧运行记录，不再视为未暴露独立评估；当前仅独立新 QA 的通用拖动调查。

D03-053 已正确打开owned scan.pdf（一页大白边），项目元素点击启用标记栏和矩形选择均确认生效。首次App.drag((260,590),(660,800))公开错误could not establish application activation before window preparation，Effect possible；复读截图无选框。


来源 `cua_issues:historical/source-records/cua-dataset/HOLDOUT04-WRITE-01-preview-rectangle-drag.md`。

[同月目录](INDEX.md)
