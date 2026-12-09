---
topics: ["window-observation", "performance"]
relations:
  follows: ["I_20261019_cua-0018"]
sources: ["cua_issues:windows/issues/CUA-0018/diagnosis.md"]
---

# [Windows] 全桌面 UIA 目录补充超时后，已选窗口本次读取没有无障碍根 · 定位

CUA-0018 的定位。编目日期 2026-10-19 采用来源标明的日期。

自有 WinForms 慢窗口仅在 UIA 的 NativeWindowHandle 属性读取上延迟五秒；另一个普通原生窗口含 Healthy editor 和只读 Guard field。没有业务应用名称分支。复制的冻结 C10 驱动 SHA-256 为 8baed3ca7135ca4f3b0f565f32d326763b6b7696a00a0548153bf10123e7bdb2。

同一个目录 lease 内，applications 等待全局补充超时，随后 surfaces 返回正常目标 node=null、provider=unavailable，约2.063秒。此时慢提供方尚未结束。独立 COM 探针对固定 HWND／PID 的 ElementFromHandle 和后代 ValuePattern 在48ms内读到 CUA healthy content 中文 😀，前台未变化。正常目标自身可读，旧代码却因目录补充设置的 RequiresRestart 跳过该目标根；这确认通用耦合机制。原实机记录中具体哪个提供方阻塞仍未知。

本机原始证据在项目 .artifacts/ga-directory-isolation-20261019-1125/baseline-1，保留目录协议、只读探针、独立时序及夹具日志；正式归档随验证记录补齐。C11 原型及冻结后的三轮 shared 验收均在五秒慢调用尚未结束时取得正常根和完整文字，跨 lease 的原根引用继续可用。冻结后的三轮还通过公开 SDK 实际替换中文／emoji，读回值及独立夹具状态一致，Guard field 和前台未变化。

来源 `cua_issues:windows/issues/CUA-0018/diagnosis.md`。

[原记录 · \[Windows\] 全桌面 UIA 目录补充超时后，已选窗口本次读取没有无障碍根](I_20261019_cua-0018.md) · [同月目录](INDEX.md)
