---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/research/observation/windows-selection-acceptance-2026-10-13.zh-CN.md", "document-revision:033ceb3744a0f9596bc1b47bff21ffcf8eba3b06"]
---

# [Windows] Windows 窗口与应用选择验收

研发或验收记录。日期 2026-10-13 采用来源标明的日期。

最近的 Windows ReAct 记录为 tools/react_demo/runs/2026-10-13T06-42-56-465Z-15t0vrzu/trace.jsonl。源码和轨迹共同证明的选择问题：

computer.read() 提供 app="instance:…"，但随后 computer.app(...) 的应用目录解析不认识该窗口标识。

## 验证及边界

早先 ReAct “打开记事本”的整任务没有重跑，应用启动仍未实现。开始菜单 Toggle 返回后，本轮探针没有观察到菜单真正打开，不能据此宣称开始菜单发现问题已经解决。

“设置”窗口仍可能只暴露宿主外壳；与上一轮已知窗口得到 204 个节点的样本及本轮后续成功不同，尚未证明具体成因。窗口选择成功不等于主体 UIA 完整。

原件涉及 原始问题与本轮修改、实机方法与结果。

原件 `cua-programmatic-toolkit:docs/research/observation/windows-selection-acceptance-2026-10-13.zh-CN.md`。 版本 `033ceb3744a0f9596bc1b47bff21ffcf8eba3b06`。 内容摘要 `696551614131a599`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/033ceb3744a0f9596bc1b47bff21ffcf8eba3b06/docs/research/observation/windows-selection-acceptance-2026-10-13.zh-CN.md)

[同月目录](INDEX.md)
