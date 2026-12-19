---
topics: ["input-routing"]
sources: ["cua_issues:historical/source-records/cua-dataset/AUDACITY-INPUT-01-audacity-filename-partial.md"]
---

# AUDACITY-INPUT-01：Audacity导出文件名每次只输入一个字符后partial

原始问题快照 `AUDACITY-INPUT-01-audacity-filename-partial`。日期 2026-11-04 采用来源标明的日期。

## 来源所载现象

状态：待解决。归属：跨层兼容；归因证据：已确认。

原及当前合法编辑初态下App文字输入都只消费首字符，随后同窗AX接收者变为不同对象；首字符实际发送、后续正文被连续性guard阻止。属于Audacity接收链与SDK定向连续输入的确定兼容缺口。


## 定位或复核

Audacity4.0.1，worker02新owned8s cua-name-source8s，先普通取消Root已封存的旧Pitch QA modal，保留原narration根。新Export的原Name317/t324经一次截图坐标click＋CmdA确认为Untitled／focused=true／选区[0,8)。016唯一 App.typeText("narration_8s") 仍partial；017独立原App图及保留原Element readText实际只有n／total1／[1,1)。

新增能力负证来自输入前已全选编辑态的既有默认snapshot1287（无额外探针）：原t324的 AXUIElementIsAttributeSettable 对AXSelectedText与AXValue均status0／false。此前拟议的原生selected-text插入路线没有成立；不能把不可写的whole-value或插入意图换成replacement。本轮未重复settle/keycode轴、未做生产修改，历史第二类遗留／反证与待归因状态保留。模型容量恢复是环境记录，不算SDK失败；唯一Name调用已按冻结client核验无重放。


来源 `cua_issues:historical/source-records/cua-dataset/AUDACITY-INPUT-01-audacity-filename-partial.md`。

[同月目录](INDEX.md)
