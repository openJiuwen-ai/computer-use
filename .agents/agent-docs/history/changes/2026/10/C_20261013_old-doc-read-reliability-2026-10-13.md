---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/research/observation/windows-read-reliability-2026-10-13.zh-CN.md", "document-revision:033ceb3744a0f9596bc1b47bff21ffcf8eba3b06"]
---

# [Windows] Windows 读取可靠性：根因、修复与验收

研发或验收记录。日期 2026-10-13 采用来源标明的日期。

日期：2026-10-13。范围是“主体偶发缺失 → 阻塞后的隔离与恢复 → 截图兜底”。模型仍使用现有 Python Computer → App → Element API。本轮不改点击／输入策略、不实现按应用名选择的修补路线。

当前实现见 Windows 原生读取方案。所有实机证据位于仓库忽略目录 .artifacts/windows-read-reliability-20261013/，包含原始 UIA 探针、代码哈希、JSON 结果、图片和前台／鼠标采样。未将用户桌面截图及原始正文纳入版本库。

## 验证及边界

Windows 交互会话中编译真实生产 C# 源码及截图 helper；Python SDK 使用同一套生产协议，不以 mock 声称 Windows GUI 验收通过。最后一轮记录为 r9/。

正文尚未发布 · 首次原始树 7 节点，发布后旧对象和新对象均为 8 节点；公共 App 读可取得正文

原件 `cua-programmatic-toolkit:docs/research/observation/windows-read-reliability-2026-10-13.zh-CN.md`。 版本 `033ceb3744a0f9596bc1b47bff21ffcf8eba3b06`。 内容摘要 `c15a907a184acee7`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/033ceb3744a0f9596bc1b47bff21ffcf8eba3b06/docs/research/observation/windows-read-reliability-2026-10-13.zh-CN.md)

[同月目录](INDEX.md)
