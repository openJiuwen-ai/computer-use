---
topics: ["input-routing"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/domestic-input-20261018.zh-CN.md", "document-revision:bd4b3a661f25c980027ffa5080ed363f217e79d9"]
---

# 国内应用 GA 问题：输入优化与独立复验

研发或验收记录。日期 2026-10-18 采用来源标明的日期。

2026-10-18，macOS 26.6.1（25G76）／Apple Silicon。此轮延续首轮操作账本，按具体操作优化，不以任务最终完成代替操作验证。角色 B 为主 Agent，角色 A 为 ga_independent_a；桌面按阶段独占。飞书原非空搜索编辑器的替换拒绝已修复，并有独立三轮、共 9 次实际效果复验；本轮不判定整体达到 GA。 WPS 元素按键限制保留，百度网盘及新发现的哔哩哔哩图树时序问题继续定位。

哔哩哔哩普通 TextField 不适用新 TextArea selectAll 分支，但没有旧构建同初态配对，不能仅据此证明不存在任何交互回归。A的实际输入先未体现在图树中，后续出现；因此第一次空读既不能代表成功，也不能证明永久丢失。百度同样出现后续页面带有已输入query、截图却仍旧页的现象，暂未证明两者同机制。

## 机制与选择

仅修改 macOS 指定文本元素全文替换的内部准备与选区合同；公开 Python API、协议、读取及压缩逻辑未改变，没有应用名称分支。桌面为 shared，宿主允许前台辅助，仍后台优先；未对整个过程作“始终后台／鼠标不动”的声明。

源码基线 ec98eb20b0d23d3323674628e7205785a3aa73e4 加本轮未提交差异。最终候选驱动 SHA-256：a8fb902896c6ab29f79790608b050f3fa71e483928bd85ad0e84ad12262bf51a。文件指纹与 B 原始验收入口在本地 .artifacts/ga/20261018-control-repair/handoff-v2.json。A 另行验证安装 MCP 的真实 worker／driver 及加载版本，不把磁盘文件哈希等同于运行版本。

## 验证及边界

旧源码基线，生成文本导致数字选区折叠 · setter 1次、正文未变，复现原失败 · marker-baseline-unlocked.log

第一候选，内部文字／组继承可写能力 · 与飞书同机制拒绝；失败保留 · marker-owned-parts-old.log

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/domestic-input-20261018.zh-CN.md`。 版本 `bd4b3a661f25c980027ffa5080ed363f217e79d9`。 内容摘要 `501898ac3fd1549b`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/bd4b3a661f25c980027ffa5080ed363f217e79d9/docs/archive/acceptance/2026-10/control/domestic-input-20261018.zh-CN.md)

[同月目录](INDEX.md)
