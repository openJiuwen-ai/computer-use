---
topics: ["build-runtime", "verification"]
sources: ["cua-docs:ga-installed-sdk-package-20261103.zh-CN.md"]
---

# 2026-11-03 SDK 独立安装 v1 快照验证

研发或验收记录。日期 2026-11-03 采用来源标明的日期。

状态：该源码快照的 sdist、wheel、独立普通安装、逐文件验证、安装目录原生构建及权限检查，以及行内长文本／TextEdit 两条真实链均已完成。 冻结后又发现桌面 renderer 残留旧 mode 读取，以及原元素已精确命中、但没有 AX action 时的前台窗口定向鼠标路线缺口；根仓已按局部资格修复，未放宽未知或非精确命中的边界。这个 v1 快照不包含后续修正，只作为安装路径验证证据，不能作为最终源码验收。新 v2 快照 已完成安装及实际验收；旧产物全部保留。

打包阶段运行 run_final_acceptance.sh --package-only，后续由根代理分段运行原生及 UI 验收。新目录为：

## 验证及边界

每个 harness 关闭自己的 SDK transport；TextEdit 不执行应用级退出。若失败时自有文档仍打开，保留状态和证据，不能为了清理去操作未经确认的文档。runtime 只有在 runtime-before.json 证明本轮首次创建、相关进程均已关闭时才可删除；不要动其他 runtime 或根仓 driver。

构建和 UI 结果需由根代理追加到实际验收记录。本轮静态成功只证明包装、依赖和源码对应，不能替代 SDK 实际效果或完整 GA 验收。

原件涉及 已完成的对应关系、v1 分段重现命令（最终源码请使用 v2）、1. 原生构建前记录，再从安装包构建、2. 检查系统权限、3. 原元素长文本与同元素 Return、4. TextEdit 自有文件完整链。

原件 `cua-docs:ga-installed-sdk-package-20261103.zh-CN.md`。 内容摘要 `928fa64de1f7f836`。

[同月目录](INDEX.md)
