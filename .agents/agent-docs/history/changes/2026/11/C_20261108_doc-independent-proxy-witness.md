---
topics: ["project-evolution"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D12-063/attempt-001/control/independent-proxy-witness.zh-CN.md"]
---

# D12-063 独立见证与判定

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

冻结任务要求在自有 Shotcut 工程中生成指定素材的代理，切入代理预览并正常播放，完成 640×360 的正式导出并确认它使用原始素材。以下判定在模型完成或终止后执行。验证步骤、原始对照和证据均与模型输入分开。冻结任务 · 准备计划

精确初态 · 独立绑定本轮自有 Shotcut PID/CG 窗口、自有工程 project.mlt、完整 12 秒 V1 原片、Fit、代理关，活跃的自有 proxies/ 与输出目录为空。原片 SHA-256 为 fa97b3fbd4902cdc5c7ffc33cde186a11984453dafee191ccde985599bb8bf20。将当时原有 Shotcut PID/窗口和共享配置独立封存。 · 启动、文件选择或权限停在未满足初态时记环境或准备阻塞，区分是否曾派发原任务。

## 机制与选择

已安装版本 26.2.26 的自动代理生成判断要求宽、高都严格大于 round(1.3 × 代理高度)。这份 640×360 原片在 360p、540p、720p、1080p 时不满足阈值，None 则使用 540p 作为生成尺寸。本轮真实菜单只有这五项。因此此素材在正常 UI 提供的缩放档位中不能走自动生成，需要在准确的 V1 clip 上通过 Properties > Proxy > Make Proxy 请求生成。360p 代理仍可能是 640×360，实际作业源证据尤其重要。在高分辨率设置开启后若没有实际代理作业，先核查对应机制及 UI 操作，单凭开关或空目录不足以归为 SDK 丢操作。

导出生成作业图时，独立的 Export Use preview scaling 与代理模式同时开启才保留代理。源码规则可以解释现场表现。对这个实际作业取证时，优先使用 Jobs 行的 View XML，验证活动素材引用。Jobs 行保留与自有进程生命周期相关，应在关闭前归档。获取到子进程配置时，保存原文、来源、时间和哈希，并将消费图与目标文件对应。若取证先后需要打开详情，原始模型任务日志与后续操作者调用分开。导出源码 · Shotcut Jobs 文档 · 开发者对实际导出来源的验证方法

原件 `cua-docs:evidence/replay-200-20261108/tasks/D12-063/attempt-001/control/independent-proxy-witness.zh-CN.md`。 内容摘要 `e19bc52b588fe2cf`。

[同月目录](INDEX.md)
