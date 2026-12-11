---
topics: ["project-evolution"]
relations:
  follows: ["I_20261019_cua-0020"]
sources: ["cua_issues:windows/issues/CUA-0020/issue.md#L18", "cua_issues:windows/issues/CUA-0020/issue.md#L40", "cua_issues:windows/issues/CUA-0020/issue.md#L43"]
---

# [Windows] 腾讯会议常规设置的复用行偶发缺少复选框节点 · 调查与处置补记

原卡 `CUA-0020` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 当前处理结论（2026-10-19 C17）

原段落标明的日期。

接受该页面的 UIA 暴露限制，保留已实测的截图点击路线，不计作机制修复。从“视频”返回“常规设置”后，麦克风行出现与原摄像头行同类的可见复选框缺失。先保存同次原始采集，再用独立 COM 对照：Raw／Control／Content、FindAll、缓存子项三轮均为空，命中点只到行容器。Codex Computer Use 在同一窗口同一现场也缺少该节点。

缺失现场的源码 MCP 三轮视觉操作均实际勾选并恢复关闭，树始终没有该节点；正式 Codex 入口也完成一轮开启／关闭。三个新应用／驱动环境中的无 UIA 子项原生夹具均通过，无关输入框不变。重开设置后，两项入会默认值均 off，原图与 UIA 一致。

接受范围为 Windows 11、exclusive、当前固定设置窗口可被观察并接受截图点击；必须逐次核对效果。窗口身份、模态、坐标或图像证据不足时仍停止，不猜测缺失状态，不伪造标签或按应用名豁免保护。

C17 麦克风现场的 UIA 暴露边界已确认；Qt 内部触发原因仍未知。C13 摄像头旧遗漏未取得同现场直接 COM 对照，故根因可信度保留 likely，不把摄像头正常状态下三轮视觉点击算作旧缺口修复。若同窗视觉输入也失败或发生越界，重新打开问题。

原件 `cua_issues:windows/issues/CUA-0020/issue.md#L18`。

## C13 原始发现及后续历史

原段落标明的日期。

C14补证：固定同一C13候选的新源码MCP环境中，连续三次读取和一次关闭重开均正常。直接Raw／Control／Content遍历、FindAll、缓存子项与驱动返回一致；LegacyIAccessiblePattern存在但GetIAccessible返回null，MSAA枚举不可用。未复现旧缺口，未改产品，未完成缺失现场的原生对照或视觉输入，状态不变。见诊断补充及新证据。

原件 `cua_issues:windows/issues/CUA-0020/issue.md#L40`。

## C13 原始发现及后续历史

原段落标明的日期。

C16：本轮显式导航至常规设置后，摄像头与麦克风复选框都在UIA中且off，并与原始截图一致；一次存在样本不证明间歇遗漏已修复，保持diagnosing。 证据位于本机 .artifacts/ga-foreground-recovery-20261019-181329/business-g/，敏感原图及原文未复制到公共问题库。

原件 `cua_issues:windows/issues/CUA-0020/issue.md#L43`。

[原记录 · \[Windows\] 腾讯会议常规设置的复用行偶发缺少复选框节点](I_20261019_cua-0020.md) · [同月目录](INDEX.md)
