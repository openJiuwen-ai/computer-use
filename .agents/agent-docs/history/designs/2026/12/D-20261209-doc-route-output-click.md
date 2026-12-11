---
topics: ["input-routing", "architecture"]
sources: ["computer-use:docs/design/route-output-linux-click.md", "document-revision:d4c872500b13ceae5409a4e0852e9f56c181a15f"]
---

# [Linux] 路由输出合同与 Linux 点击命中修复

设计或调查。日期 2026-12-09 采用Git 提交日期。

route_task 原先把任务、候选、先验分数和结果拼成自由文本。现在模型收到固定 key/value 的 JSON，journal 和 CLI 消费同一份结构化 route。路由正常返回与任务完成分别表达；排名估计进入诊断而不重复进入模型上下文。

Linux 原生命中查询到 page tab list 后，其子命中查询可能返回 NULL，而其唯一选中子页仍能继续查询到真实编辑器。原逻辑的命中链停在粗粒度祖先，错误拒绝正常点击。修复只在原目标确属该选中分支时继续原生命中查询，仍要求命中原始目标，并保留窗口和输入派发前复查。

## 机制与选择

NativeElementPointer._selected_branch_hit() 仅在粗粒度原生命中停在容器后参与。原目标的有界实时父链必须证明它属于唯一选中子页；观察到竞争兄弟区域时不得绕过。沿选中子页继续调用 provider 原生命中接口，再由既有逻辑确认是原目标。子页标签自身的无效几何不能否定其内容区域的有效原生命中。

provider 回调后重新确认选择状态；后续鼠标移动与派发前检查复用这条查询路线。选择变化、遮挡或不同真实接收者继续阻止对应点击路线。已精确命中的正常路径不依赖 Selection 接口。不按应用名特判，不用坐标包含或 focus 代替 click，不扩大输入权限。

## 验证及边界

在 develop 56c0e3e 上先只应用回归测试，6 个最小用例全部按预期失败：兜底输出不能解析为 JSON、四个几何/命中诊断用例丢失原因、选中页内容原生命中被错误拒绝。集成修复后，这些用例随完整相关测试通过。

Agent/routing/CLI 与 Linux 点击几何、写入准备、可选输入候选：162 passed。Agent 集成使用本机固定回复模型端点，确认模型收到的 JSON 与 journal.route 一致。

原件 `computer-use:docs/design/route-output-linux-click.md`。 版本 `d4c872500b13ceae5409a4e0852e9f56c181a15f`。 内容摘要 `7f5ad5b9f83a2ad1`。

[查阅来源文件](https://gitcode.com/openJiuwen/computer-use/blob/d4c872500b13ceae5409a4e0852e9f56c181a15f/docs/design/route-output-linux-click.md)

[同月目录](INDEX.md)
