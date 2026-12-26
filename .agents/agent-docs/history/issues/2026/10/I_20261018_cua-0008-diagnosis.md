---
topics: ["foreground", "window-observation", "performance"]
relations:
  follows: ["I_20261017_cua-0008"]
sources: ["cua_issues:windows/issues/CUA-0008/diagnosis.md"]
---

# [Windows] 前台准备失败与节点采集预算相加超过隔离超时，丢弃本可返回的部分无障碍树 · 定位

CUA-0008 的定位。编目日期 2026-10-18 采用来源登记日期。

正式节点 inspect 的 query 含字段、关系、maxNodes=1000。两次在约 5015/5016ms 得到 observation_unavailable、工作进程终止，源见 selected-protocol.json。不是因为这次返回空值而推断控件没有内容。

backends/windows/NativeIsolatedRuntime.cs:119 对每个非写命令，从发送起最多等待 5000ms。超过后回收整个 UIA worker，已采集节点无法交付。

NativeRuntime.cs:220–223 在同一个 inspect 内先 PrepareRead(..., true)，再 reader.Inspect。

来源 `cua_issues:windows/issues/CUA-0008/diagnosis.md`。

[原记录 · \[Windows\] 前台准备失败与节点采集预算相加超过隔离超时，丢弃本可返回的部分无障碍树](I_20261017_cua-0008.md) · [同月目录](INDEX.md)
