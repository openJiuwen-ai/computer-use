---
topics: ["input-routing", "foreground"]
sources: ["cua_issues:historical/source-records/cua-dataset/DIVERSE04-WRITE-03-ellipse-drag-frontmost.md"]
---

# DIVERSE04-WRITE-03：前台不可确证时的椭圆绘制拖动未成功

原始问题快照 `DIVERSE04-WRITE-03-ellipse-drag-frontmost`。日期 2026-12-09 采用本次登记日，实际事件日期待考。

## 来源所载现象

状态：待环境复验；本轮已完成单窗口匹配对照，双方未成功，按用户规则不继续修复此项。

Inkscape1.4.4，exclusive，driver e6e120；唯一 initial-photo-pair.svg、两张完整图片、Ellipse工具已选、无修改标记。项目一次 App.drag((70,120),(260,310)) 在 prepare_receiver 激活阶段失败：requestedInputState=none、notDispatched、cleanupcomplete、global0，后态无圆且无星号。原生只证明项目鼠标未发送，不证明应用拖动能力不存在。


来源 `cua_issues:historical/source-records/cua-dataset/DIVERSE04-WRITE-03-ellipse-drag-frontmost.md`。

[同月目录](INDEX.md)
