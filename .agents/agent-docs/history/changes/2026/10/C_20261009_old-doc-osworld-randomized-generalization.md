---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-randomized-generalization.zh-CN.md", "document-revision:c5882cbd0be3275f6f616dba7d032cfe0986e69d"]
---

# OSWorld 随机跨应用验收（2026-09-27）

研发或验收记录。日期 2026-10-09 采用Git 提交日期。

缺输入时不收敛。 第 5 题空目录已经可见，模型仍扩大搜索，甚至查看本轮轨迹目录。应在指定范围没有必需素材时报告缺失，而不是把其他图片或截图当替代输入。这属于 Agent 的任务范围与停止判断，后端无法靠点击校验替代。

规则转换夹带内容纠正。 第 8 题 C29 应为 Dumblodore: Dumb And Dumber，模型输入了 Dumbledore: Dumb And Dumber；C27 输入 Edge Of Puip-fre Fiction，Gold 为 Edge Of Puip-Fre Fiction。这不是错位：工具调用中的字面量与落盘值一致。对规则明确的批量清理，应使用可检查的变换或应用公式，保留原拼写，而非逐条凭语言直觉重写。

## 机制与选择

OSWorld 定义版本：b138d348256078fa634fc3b73567a7337c793e6b；素材版本：xlangai/ubuntu_osworld_file_cache@1e112283c4ecb08d6fed8069bca7de74fa2f12aa。

种子：9aa5caa7eb7940677bc8d80140dc29b0。按类别排序任务 ID，使用 Python Random(str_seed).sample：Chrome、VS Code、GIMP 各 2 题，Writer、Calc 各 1 题。排除之前十题，完整候选池和排除列表见抽样清单。这是分层抽样，不是整个 OSWorld 的均匀随机抽样。

## 验证及边界

本地证据根目录：.artifacts/osworld-generalization-20260927/，不把密钥、配置文件、截图或用户窗口标题提交到 Git。

sample.json：固定样本、完整候选池、种子、原始指令、配置、评测定义和版本。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-09/integration/osworld-randomized-generalization.zh-CN.md`。 版本 `c5882cbd0be3275f6f616dba7d032cfe0986e69d`。 内容摘要 `29feaf2de4403234`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c5882cbd0be3275f6f616dba7d032cfe0986e69d/docs/archive/acceptance/2026-09/integration/osworld-randomized-generalization.zh-CN.md)

[同月目录](INDEX.md)
