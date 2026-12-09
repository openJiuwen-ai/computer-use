---
topics: ["project-evolution"]
relations:
  follows: ["I_20261208_cua-0462"]
sources: ["cua_issues:issues/CUA-0462/diagnosis.md"]
---

# [macOS] 出款金额显示已改为 120.00，业务却按 431.88 创建请求 · 定位

CUA-0462 的定位。编目日期 2026-12-08 采用来源登记日期。

发现与复验日期为 2026-12-08，所属批次为 os-omni-macos-2026-12-03。四组各自从官方初始化器重设的模拟账户开始。验证程序只读取业务数据库。所有出款均通过同一个应用的 Request payout 控件提交。客体运行正式批次的 SDK 和驱动。

A · 定向点击有标签的 Amount、Note，分别调用元素替换 · 否 · 431.88 · Weekly payout request

B · 屏幕坐标全局点击同一有标签输入，向系统发送真实键码。焦点框回读 120.00、abc · 否 · 431.88 · Weekly payout request

来源 `cua_issues:issues/CUA-0462/diagnosis.md`。

[原记录 · \[macOS\] 出款金额显示已改为 120.00，业务却按 431.88 创建请求](I_20261208_cua-0462.md) · [同月目录](INDEX.md)
