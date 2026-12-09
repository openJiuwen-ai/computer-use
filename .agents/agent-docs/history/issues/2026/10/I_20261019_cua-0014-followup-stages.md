---
topics: ["project-evolution"]
relations:
  follows: ["I_20261019_cua-0014"]
sources: ["cua_issues:issues/CUA-0014/issue.md#L18", "cua_issues:issues/CUA-0014/issue.md#L26"]
---

# [macOS] Finder列表文件行Element单击因cell命中路径未获确认而拒绝选择 · 调查与处置补记

原卡 `CUA-0014` 中的调查与处置，按各段落注明的日期依据编入 2026-10-19。

## 原子操作对照复核（2026-10-19）

原段落标明的日期。

A：对应元素单击有成功记录，项目原子修复已复验。 原项目指定文件行Element.click拒绝，Codex对新读取同文件行click(90)真实单选，属于对应元素操作。后来坐标恢复不参与这个成功对照；新构建两个真实文件行的一次元素单击已独立验成，有限fixed结论保留。

本次只复核历史证据，没有新增实机操作或修改产品；项目复验、恢复能力、优先级与处置分别保留。

原件 `cua_issues:issues/CUA-0014/issue.md#L18`。

## 当前结论：直接cell中的被动命中选择已修复

原段落标明的日期。

关闭本卡定位的macOS row直接AXCell中被动原生命中无法建立controlPart归属的缺口。公共Python仅8行修改，新10测试；NativeExecution/NativeElementPointer、driver75和C9无改动。独立A新worker38046实际加载module bccfc4e…，childdriver38047仍75；普通Outline最小原生正例有原生回调及双侧真实选择，真实Finder对ga-outline.md及原ga-owned-archive.zip分别Element单击，仅选对应1项、精确URL和原图一致，未打开、重命名、双击或坐标兜底。

原件 `cua_issues:issues/CUA-0014/issue.md#L26`。

[原记录 · \[macOS\] Finder列表文件行Element单击因cell命中路径未获确认而拒绝选择](I_20261019_cua-0014.md) · [同月目录](INDEX.md)
