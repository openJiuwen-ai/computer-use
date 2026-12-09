---
topics: ["window-observation", "build-runtime"]
relations:
  follows: ["I_20261017_cua-0004-fca0e3b4f"]
sources: ["cua_issues:windows/issues/CUA-0004/diagnosis.md"]
---

# [Windows] exclusive 下读取已观察到的原生日期日历弹窗，会失去该弹窗并返回窗口已关闭 · 定位

CUA-0004 的定位。编目日期 2026-10-18 采用来源登记日期。

不能把所有窗口都无条件激活作为观察前提；对于已有真实原生边界和非激活契约的表面，需要保留它及拥有者的工作关系，读取不要求该表面独占前台。不得静默改投父窗口、按应用名跳过、绕过模态或身份保护。普通窗口最小化恢复与真正模态跟随需保持。

与CUA-0003独立：0003是日期setter无效果，0004是观察准备激活销毁弹窗，需要不同修复与验收。0004当前是Windows原生读取／前台准备问题，不属于公共Python正文展示。

来源 `cua_issues:windows/issues/CUA-0004/diagnosis.md`。

[原记录 · \[Windows\] exclusive 下读取已观察到的原生日期日历弹窗，会失去该弹窗并返回窗口已关闭](I_20261017_cua-0004-fca0e3b4f.md) · [同月目录](INDEX.md)
