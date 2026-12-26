---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/osworld-app-a11y-20261020.zh-CN.md", "document-revision:1b90088029fa1ddfa49f96bd3cfd52a25ec1656d"]
---

# OSWorld 2.0 任务应用：本机读写探索与阻塞修复

研发或验收记录。日期 2026-10-20 采用来源标明的日期。

MuseScore 的搜索框在准备输入过程中引用失效，工具未发送文字。Codex 的对应元素 setValue 也报告不可写；A027／A028 已通过显式截图点击、App 输入及图树读取恢复，搜索值实际变为 A11y-score，结果同步变化。该替代路线不等于原 Element 操作通过，也不能据双方各自失败推断原 Element 问题必然无解。

Blender 的 F2 确实打开 Object Name，但随后普通输入／Return 没有将 Cube 改名，独立 Codex 图像仍为 Cube。回执 dispatched 不记为输入成功。最终 A103／A104 的新 F2 原 typeText('GA-Cube') → Return 仍为 Cube。A105 另开并确认新的 F2 框后，A106 显式 paste，先看输入框已为 GA-paste，A107 Return 后 Outliner 与属性名均为 GA-paste；公开恢复可用，未保存。原 typeText 仍是 P2 缺口，不被恢复补成成功。

## 机制与选择

日期：2026-10-20。此轮按应用和原子操作检查，不执行完整 OSWorld 任务评分。原始请求是用本项目尝试任务涉及的各个应用，记录并修复确实阻塞使用的问题。

## 验证及边界

18 项主要任务应用均作过项目读取尝试，16 项取得工作界面及至少一条局部实际操作效果；其中字段值、原生动作、图像键盘和替代恢复分别列在上表。GIMP、Thunderbird 的启动环境阻塞没有算作工具通过。办公套件只覆盖已列组件，未执行 82 个完整任务评分，不宣布整 App 或 GA 通过。

本轮采纳两处通用执行修复：失效的可选焦点引用不再中断有效目标的上下文查询；窗口定向 button 不再未经证明就派发后台首击，获准辅助时先建立应用激活再准备精确窗口。前者查询机制独立复验通过，GeoGebra 原 Element 操作仍有准备预算问题；后者 7 项原生机制实效及两份 clean WPS 实际操作链通过。不增加模型 API、业务应用名特判、激活内容点击或未知效果重放。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/release/osworld-app-a11y-20261020.zh-CN.md`。 版本 `1b90088029fa1ddfa49f96bd3cfd52a25ec1656d`。 内容摘要 `e871bb3c745730c4`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/1b90088029fa1ddfa49f96bd3cfd52a25ec1656d/docs/archive/acceptance/2026-10/release/osworld-app-a11y-20261020.zh-CN.md)

[同月目录](INDEX.md)
