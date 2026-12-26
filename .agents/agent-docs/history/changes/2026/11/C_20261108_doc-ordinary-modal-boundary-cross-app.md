---
topics: ["input-routing", "window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/catalog/ordinary-modal-boundary-cross-app.zh-CN.md"]
---

# 旧普通模态阻断窗口坐标输入的交叉复核

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

当前源码基准是 277319811595847e680300891ffad1b4bef08b5e。结论来自已签名的真实运行记录、配对原生对照和源码。两次应用故障进入同一派发前拒绝分支，现有记录还不能确定具体阻断身份，也没有安全的一般性撤销依据。

D11-072 Scribus，bf45f84 / 98b39ca · req5 的 New Document ref0 为原生普通模态，AX OK 后 req24 回主窗。对当前 Insert Frames ref6 的 e4/e7 坐标输入在 req128/193 的 begin 拒绝，effect=none，同窗 AX 操作有实际效果。e11 AX OK 插入 50×30 mm 框，req383/392/410 确认 ref6/7 已结束，req412 仍拒绝主窗 ref1；新会话用同一点选中了该框。 运行证据 · ref0 是优先怀疑对象。缺拒绝当次的精确 blocker、原始 CG 存续和 AX 代理证据。

## 机制与选择

窗口截图点位进入原生 inputWindowScope，在固定本次窗口根和点位表面后重采目录，重建目标的当前父链 path。它将旧模态提示的 unresolved 集合扣除可证明属于另一独立文档的提示，随后要求其余集合都在目标父链内。任何不满足的提示都会在原生 begin 抛出 inputUnavailable。因此 AX 元素可以在当前模态成功，而该次截图坐标输入在开始阶段已结束。 捕获到输入绑定 拒绝分支

原生存续按精确 CG 身份和进程代际判断，过滤目录没有这一行只是较弱的事实。重新辨认旧模态依赖唯一的当前 CG/AX 关联或没有身份冲突的精确 AX 对象。已经采到精确当前对象的 AXModal=false 会解除其未决状态；旧代理失效本身没有同样含义。当前针对已脱离隐藏 sheet 的例外有正向、完整的关系证据要求，普通窗无法借用。 存续和提示维护 原生关系与模态重识别

原件 `cua-docs:evidence/replay-200-20261108/catalog/ordinary-modal-boundary-cross-app.zh-CN.md`。 内容摘要 `70a6e5404d63c524`。

[同月目录](INDEX.md)
