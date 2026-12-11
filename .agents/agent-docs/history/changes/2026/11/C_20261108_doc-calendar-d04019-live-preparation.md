---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D04-019/attempt-001/control/calendar-d04019-live-preparation.zh-CN.md"]
---

# D04-019 本地 Calendar 独立准备与交接

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

冻结初态是在 On My Mac 的 D04-Test 日历中，有且只有一个可定位的 D04-Holiday，日期为 2025-05-01，全天，无既定提醒。该日历可含已存在的其它测试事件，它们属于租约前状态。两份旧任务证据表明 Worker01 已有本地 D04-Test、D04-Test-019 和其它测试日历，因此首先做当前只读检查。历史 D04-019 使用后缀日历，当前原任务精确名称为 D04-Test。 冻结定义 既有日历的实机回读 历史初态与结果

历史和宿主准备的种子逐字节相同，384 字节，SHA-256 c5ed1dfacfe0e632527efc86bb4005e154c97526c5b849d4f848b21889dc1be6。单事件 UID 为 [邮件地址]，全天日期区间是 5 月 1 日至不含 5 月 2 日。原件无 VALARM、RRULE、邀请人或参会者。原件的 X-WR-CALNAME 是 D04-Test-019，保留原件内容并在真实导入面板另选目标。 原始 ICS 客体历史文件读回

## 验证及边界

用 Calendar 实际主窗口回读日期与日历行。导入通常会跳转到 2025 年 5 月，未跳转就通过 UI Go to Date 到 5 月 1 日。发 {"phase":"baseline"}，脚本要求一条同名全天事件，并且紧接事件的 Help 行声明属于本地 D04-Test。仅打开准确事件的详情与日期/时间披露区，确认 All-day 勾选、2025-05-01、Alert 为 None、原种子备注匹配，保留无重复的搜索/日期证据。无需添加或修改时间。若 UI 替导入事件增加了默认提醒，按实际初态记录，准备侧不修改日历偏好。

封存实际初态证据后才 mark-ready，使用 --prompt agent/runner-prompt-isolated.md。该包装保留原始任务前缀，补准确对象、日期和范围，SHA e35206592d60393f9bc910ad91d36b41ebc08e80fc569a5ca5960df54f7f404c。另一个旧包装披露了冻结验收时段，不能用于本次原始派发。 提示依据

原件涉及 客体原件与运行版本、首轮只读碰撞判定、无全局输入的分阶段准备、就绪、独立验收和清理。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D04-019/attempt-001/control/calendar-d04019-live-preparation.zh-CN.md`。 内容摘要 `6ca70be689ddf47d`。

[同月目录](INDEX.md)
