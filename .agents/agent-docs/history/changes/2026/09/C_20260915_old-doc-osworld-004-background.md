---
topics: ["foreground"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-004-background.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# OSWorld 2 task 004：后台文件选择与幻灯片操作

研发或验收记录。日期 2026-09-15 采用来源标明的日期。

同一轮 2026-09-16T00-30-27.377Z-full-style-selection-context-vm-vhgbmb 在 159 次工具调用后收到模型服务的 finish_reason=network_error。Agent 没有执行未完成响应，随后结束会话；模型尚未保存或报告完成。累计 6 次工具错误，模型请求 2,540.6 秒，工具 400.5 秒，181,024 字符、30 张图；931 次原生命令中 5 次失败，316 次读取，50 次 focus 全部成功。不能将这轮中断执行当作完整成功率或与已完成任务的效率排名。

44,111 次采样始终保持计算器前台，无目标激活或覆盖前台窗口，物理鼠标和全局修饰键不变。但第 148 次从旧页复制页码对象时，系统剪贴板版本由 186 变为 187；随后模型将对象粘贴到第 18–24 页。时间对应 01:14:27.689 UTC，位于该调用的起止范围内。这次严格的不干扰验收因此失败。shared 定向输入没有隔离系统剪贴板；“不切到前台”不足以等同于“完全不干扰”。记录为运行目录 clipboard-transitions.json、summary.json。

## 机制与选择

首轮 GLM 的失败确认了另一个可规避的 UI 干扰。原生菜单关闭时 AXVisibleChildren 为 0，但 AXChildren 仍有真实命令；直接对 Open… 叶命令执行 AXPress，可以打开后台文件窗口，无需先显示 File 菜单。

在已有 App.read 中增加可选 menuPath，例如 ["File"] 或 ["File", "Export As"]。只读取所选分支的直接命令，保留当前文档窗口，避免每次默认观察附带整个应用的隐藏菜单。返回明确标注该内容来自原生菜单数据，而非当前屏幕像素。标题缺失、歧义或没有唯一子菜单时失败，不按近似名称猜测，也不打开菜单补齐。

## 验证及边界

V2 使用配置中的 GLM-5.3-Flash / high 完成只读格式及正文选择回归，轨迹为 2026-09-16T01-29-17.720Z-list-viewport-vm-JwTqSx。6 次工具调用、0 错误，模型请求 231.2 秒，工具 7.1 秒，38,617 字符、5 张图。模型正确读到当前标题的 Gill Sans / 30 pt / Black，取消对话框后先 Escape 再 Tab，选中第 22 页正文 Google Shape;386;p57。

模型结束时磁盘仍为验收前哈希。独立 SDK 随后保存，仅用于检查内存文档，得到 list-viewport-readonly-verified.pptx，SHA-256 为 189d3aef764d12ee44e9fa2423002c82c6e9e1666215774d396a951ba6f5a527。严格依赖检查报告第 14、16、18 页 XML 不同；逐项差异显示只有相邻、属性完全相同的文字 run 被拆分，原文及格式相同。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-004-background.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `15bacc07d4b0dc47`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/osworld-004-background.zh-CN.md)

[同月目录](INDEX.md)
