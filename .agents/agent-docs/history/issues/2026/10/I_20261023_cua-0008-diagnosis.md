---
topics: ["input-routing"]
relations:
  follows: ["I_20261018_cua-0008"]
sources: ["cua_issues:issues/CUA-0008/diagnosis.md"]
---

# [macOS] 豆包侧栏的元素点击已派发但未折叠，Codex点击同按钮有效 · 定位

CUA-0008 的定位。编目日期 2026-10-23 采用来源登记日期。

原journal execution170的准确目标声明AXPress／ShowMenu／ScrollToVisible，policy选择ready的native_action。AXMessaging调用原生PerformAction后返回dispatched，不承诺侧栏业务生效；两套后验均未折叠。Codex随后同按钮操作有实际效果，内部路线未知。

当时pointerHit位于按钮兄弟分支，不是已证后代；坐标可用性pending geometry。旧Codex静态Web点击选择机制只有安全hit时才优先pointer，不能拿这份参考证明本次已满足。下一步先取得当前真实AX几何／命中及对象／窗口关系，再做少量控制条件实验。不从未知效果自动重放，不以角色、名字或某个按钮未响应来全局改变点击顺序。

完整分层事实、源行及不确定性均在evidence/index.json引用的triage.txt，原始行按offset及逐行SHA冻结；未把不断追加的日志全文件hash当永久身份。当前没有已证实生产根因，不进入ready，不填修复版本。

来源 `cua_issues:issues/CUA-0008/diagnosis.md`。

[原记录 · \[macOS\] 豆包侧栏的元素点击已派发但未折叠，Codex点击同按钮有效](I_20261018_cua-0008.md) · [同月目录](INDEX.md)
