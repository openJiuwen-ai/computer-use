---
topics: ["input-routing", "window-observation"]
relations:
  follows: ["I_20261018_cua-0005"]
sources: ["cua_issues:issues/CUA-0005/issue.md#L71", "cua_issues:issues/CUA-0005/issue.md#L82"]
---

# [macOS] 普通 Chromium 搜索框输入后读回旧值，后续点击／清理期间出现新值，AX 与窗口像素不一致 · 调查与处置补记

原卡 `CUA-0005` 中的调查与处置，按各段落注明的日期依据编入 2026-10-18。

## 2026-10-18 B补证与当前取舍

原段落标明的日期。

A释放GUI后，B在同一a8fb9028构建接收现场，不先发新正文。Codex原图仍为placeholder、AX是普通中文 é🙂；仅执行根窗口已声明的Raise后，AX及图收敛为普通中文 é，emoji也消失。NSWorkspace前台前后仍是百度网盘PID61234；不能称为前台输入成功，也不能仅归因为同一字符串重新绘制，先前BackSpace延后消费等解释未排除。

项目自己的shared element('0').performAction('提高')明确拒绝，effect=none，同批后续文字未执行。Codex准备的warm状态下，项目普通TextField单次ASCII替换、另次完整Unicode替换GA读写二 é🙂、空串清空均经项目及Codex图树确认。这些不是原冷态公开恢复证据。未发Return，仅清本轮自有query；Escape未关闭建议列表，不伪称已关闭；最后MCP已reset。

B决定补证，保持diagnosing，origin／cause_confidence／priority暂不定级；不把根因未知当作P2或客观能力限制。当前没有相同冷态的可靠项目恢复／旧构建配对，仍是GA发布判定所缺证据。修复收益可能覆盖常见后台输入，但在事件、AX、绘制与捕获尚未区分时，全局改click、自动Raise或重发文字风险高，本轮不改生产策略、不关闭本卡。重新开始输入实验前先清理无待处理输入的明确初态，并串行记录同窗口旧、新构建。原TextArea修复的闭环单独交付，不以它抵消本问题。

补充证据：B原件索引及值变化补充索引。包括27文件原始图树、前台快照、6次公开项目调用的原字节journal选择及独立Codex观察；不冒充同态旧版对照或整个日志。A的原失败与新问题发现不覆盖。

原件 `cua_issues:issues/CUA-0005/issue.md#L71`。

## 2026-10-18 后续：输入消费与绘制拆开

原段落标明的日期。

本卡的后台键盘问题已再次复现：root新冷应用PID86763、主窗口工作根5、普通TextField1264；自有Guard86966前台时，项目exec411清空自有SYNCB-BACKGROUND，后台准备报告confirmed，AX仅变为0:16全选，值与图仍旧。仅Codex Raise没有改变值。随后明确做Codex click→Cmd+A→BackSpace对照，双方AX为空，而双方截图仍旧。只撤除自有遮挡后像素更新，图树部分单列 CUA-0006。

因此截图说明修正不能关闭本卡。已有证据说明AX选区setter成功不是键盘消费ACK；prepare的缓存/AX焦点声明也不能作为应用内部真实响应链证明。Codex静态focus-enforcer资料提示更完整的内部active/key-focus模拟，但本轮未恢复全部常量/状态证据，不能直接拼接有鼠标副作用的make-key记录作为生产修复。

原件 `cua_issues:issues/CUA-0005/issue.md#L82`。

[原记录 · \[macOS\] 普通 Chromium 搜索框输入后读回旧值，后续点击／清理期间出现新值，AX 与窗口像素不…](I_20261018_cua-0005.md) · [同月目录](INDEX.md)
