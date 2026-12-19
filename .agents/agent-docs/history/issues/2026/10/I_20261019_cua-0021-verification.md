---
topics: ["window-observation", "performance"]
relations:
  verifies: ["I_20261019_cua-0021"]
sources: ["cua_issues:windows/issues/CUA-0021/verification.md"]
---

# [Windows] 准备耗尽观察预算后返回空节点图，读取失败被掩盖为协议错误 · 复验

CUA-0021 的复验。编目日期 2026-10-19 采用来源登记日期。

同一会话在用户授权下自行验收。冻结候选、实际版本及边界见本轮验收。有效原生窗口测试为共享模式只读，不发送输入；业务场景为独占模式。

本批另以同一冻结生产源码编译原最小原生探针，三个新进程分别完成有效根→过期明确错误→同根新读取，0输入且前台不变；不冒称运行的是SDK驱动二进制。 见逐项审计与实际效果及本批证据。

来源 `cua_issues:windows/issues/CUA-0021/verification.md`。

[复验对象 · \[Windows\] 准备耗尽观察预算后返回空节点图，读取失败被掩盖为协议错误](I_20261019_cua-0021.md) · [同月目录](INDEX.md)
