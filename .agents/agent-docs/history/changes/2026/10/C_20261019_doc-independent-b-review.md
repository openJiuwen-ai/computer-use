---
topics: ["project-evolution"]
relations:
  related: ["I_20261018_cua-0006"]
sources: ["cua_issues:issues/CUA-0006/evidence/20261019-readonly-sync-followup/independent-b-review.md"]
---

# 百度／Bili图树不同步：B独立简审（2026-10-19）

研发或验收记录。日期 2026-10-19 采用来源文件或批次日期。

结论：CUA6的有限根因证据已经足够，没有需要新增生产代码的blocking发现。 已证“后台被遮挡时AX/内容更新与可捕获画面分离”，而不是所有情况的图树同步已修。按现有gate，Codex同条件也返回旧像素，记录兼容边界，不强迫重绘、自动Raise、前台重放或降低守卫。CUA4/5输入问题独立保留P2/deferred，不能借CUA6关闭，也不由CUA9推定同根。

本次只读问题库4/5/6、background-pixels报告、A-v3原图/原AX/oracle及当前源代码；未GUI、构建、改binary/服务、运行旧测试或重做三轮夹具。

## 机制与选择

项目缓存／展示旧图 · 固定同一native窗口、值稳定期间，以AX前读→原始window PNG→AX后读夹住采集；对照Codex原PNG。若项目原PNG新、显示图旧，定位展示；若driver原始CGImage新而编码/公开PNG旧，定位项目编码／缓存。只有Codex在同稳定状态已新而项目持续旧，才进入项目独有capture gate。 · 新capture ID、不同PNG hash、metadata时间较新均不能证明新画面。两工具可能共用系统捕获机制。

异步非原子采集 · 一次已确认输入后只读，记录AX前后值／选择、采集区间与窗口身份；前后值不同或后续无状态变化自然收敛，保留竞态解释。无需重复输入。 · 单次AX新PNG旧，或固定sleep后相同，不足以判断消费/绘制。AX稳定也只排除被观测值变化，不保证所有画面状态静止。

## 验证及边界

CUA4首页入口准备引发新editor／上下文变化，需公开click→read新editor再输入；A-v3新951单次insert真实成功，后续导航后旧951在begin阶段effect none拒绝是该次预期stale，不能称原one-call自动解析已修。百度静态keyup/input定时搜索仅作延后导航机制依据，不等于运行时已跟踪，不能指认工具多发Return。

CUA5冷态背景正文派发后AX也未变、或仅选区变，本身不属于“AX新但像素旧”。已验证公开click→replace→clear的有限热态恢复，不是冷态直接body修复。旧输入待消费时禁止盲目加第二正文，暖态Codex成功不冒充原同条件对照。

原件 `cua_issues:issues/CUA-0006/evidence/20261019-readonly-sync-followup/independent-b-review.md`。 内容摘要 `2f218915c70c2ccc`。

[相关 · \[macOS\] 后台窗口停止绘制时截图落后 AX，观察结果缺少内容时间边界](../../../issues/2026/10/I_20261018_cua-0006.md) · [同月目录](INDEX.md)
