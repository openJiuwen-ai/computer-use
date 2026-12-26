---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-mvp-fix-review.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# OSWorld 本轮修复的源码审查

研发或验收记录。日期 2026-09-24 采用来源标明的日期。

三个重点修复未发现新增的目标错投路径或无依据的信息删除。改动分别发生在图像交付身份、拒绝查询后的观察寿命、模型文本呈现层；没有以放宽原生窗口或输入接收者校验来换取成功率。

4f60baf：仅同一实例、同一窗口、同一历史周期且 PNG 原字节一致时保留已交付坐标帧。保留的是旧 appRef，不是把新截图几何套到旧图；键盘和元素引用仍更新。实际坐标动作经 Driver.target → ScreenCapture.point → observedWindow 再校验进程寿命、文档、窗口 ID/PID、几何和已知弹窗边界。窗口移动或消失会拒绝，不会因图像相同而静默改投。测试覆盖未交付、不同图片/窗口/实例、失效观察、历史重置和字节修改。

## 机制与选择

> 历史记录：保留当时的设计、诊断或验收结论。当前接口与支持范围分别见 Agent API 和 支持状态。

2026-09-24，审查范围为 2f4a782..ef024e7 和本轮验收记录。本次只读源码与既有测试、记录，未操作桌面，未重新运行整套测试。

## 验证及边界

验收文档区分了任务失败、预打开条件下的编辑成功、模型过程陈述和实际产物，没有把工具回执当作任务完成。约 72% 的收益明确为离线重放字符量变化，不是 token、速度或成功率测量。后台键盘/菜单准备限制仍有独立记录；这些观察修复不构成该限制已解决的证据。

7258bb0 新诊断只在 COMPUTER_USE_DIAGNOSE_INPUT=1 开启时增加 AX 诊断查询；默认路由、等待和输入策略保持。日志字段仅含原生身份、角色、状态和解析来源，不含正文、输入值或文档路径。6555525 的产物检查收紧了同表格/章节关系、图表真实引用及文字格式判断，没有发现据此放宽任务成功条件的改动。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-mvp-fix-review.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `a5a914e45dbc9a3c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/osworld-mvp-fix-review.zh-CN.md)

[同月目录](INDEX.md)
