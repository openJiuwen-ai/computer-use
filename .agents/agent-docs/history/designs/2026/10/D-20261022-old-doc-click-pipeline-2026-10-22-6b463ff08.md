---
topics: ["input-routing", "window-observation", "architecture"]
sources: ["cua-programmatic-toolkit:docs/research/control/click-pipeline-windows-2026-10-22.zh-CN.md", "document-revision:505c4a16c31957ad80dc5b467a0000540ac488e5"]
---

# [Windows] Windows 点击派发 pipeline：调研与设计依据

设计或调查。日期 2026-10-22 采用来源标明的日期。

公共 候选规则先保留按钮／次数／坐标语义：坐标、右中键、重复点击只能选 pointer；普通元素单左键可按明确角色及动作能力选择原生动作。Windows exclusive 在元素指针合同受支持且几何没有缺口时直接排除语义候选，不只是将 pointer 排在前面；shared 保留可用的后台原生动作。显式 performAction() 不受物理点击偏好影响。

这一模式差异有实测背景，不可借重构直接删除。2026-10-15 验收记录 Qt Toggle 只改 checked，未触发 clicked；真实元素鼠标点击触发 clicked，选择下拉项触发 activated。对应 Qt 夹具和 验收脚本分别观察状态与回调。新合同可将它表达为 equivalence／delivery affinity，但首轮迁移必须保留 exclusive 元素 click 的现有物理行为，shared 的原生路线也不能因物理路线缺少前台而一起失效。

## 机制与选择

建议 Control/Click/Pipeline.cs 组织以下分支，保留原有通用 native operation 的期限、绑定、互斥 lease 和去重记录：

选定路线的准备、最终原生检查及派发在同一个原生 execute 边界中组合；UIA/Win32 检查之间仍可能发生系统变化，不能宣称实现原子 UI 事务。每次实际 SendInput 前保留足够近的轻量原生重验；无需每个 Pass 重遍全树或产生额外 RPC。元素路线可在请求发送前重新解析同一原对象的当前点，但截图路线不得偷偷把旧图像点重锚到新窗口位置。

## 验证及边界

首轮以行为保持的结构迁移为主：保留 shared 的后台语义优先、exclusive 元素点击的物理优先、显式 action 与坐标语义、same-HWND 未确认 UIA 叶命中的现有降级、nonactivating popup owner 就绪、已派发后无重放，以及无条件配对释放。单独将 accepted=0／partial 精化作为行为变更验收，不能只修改旧测试期望。

Win32／WPF／Qt 控件：Invoke、Toggle、Select、clicked、activated 计数分开 · shared 与 exclusive 的现有结果不退化；语义状态变化不冒充鼠标回调；单击一次、双击形状正确

原件 `cua-programmatic-toolkit:docs/research/control/click-pipeline-windows-2026-10-22.zh-CN.md`。 版本 `505c4a16c31957ad80dc5b467a0000540ac488e5`。 内容摘要 `afc090175c71970d`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/505c4a16c31957ad80dc5b467a0000540ac488e5/docs/research/control/click-pipeline-windows-2026-10-22.zh-CN.md)

[同月目录](INDEX.md)
