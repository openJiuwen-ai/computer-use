---
topics: ["project-evolution"]
sources: ["cua-programmatic-toolkit:docs/proposals/v5-execution-backend.zh-CN.md", "document-revision:a5cf4d9fa478b9db645b808e3688f8dd6a94097b"]
---

# Computer Use v5：Python 公共核心与原生驱动的最终设计

设计或调查。日期 2026-10-20 采用Git 提交日期。

成功标量放 values，缺失、unsupported、error、timeout、truncated 放逐字段状态；动作和关系各有自己的完整性。保留已请求字段、原生属性名称、来源 observation、采集区间和未读引用。

能力分为三层：系统声明、公共意图支持、所选原语实时 readiness。false、不存在、未读取和无法读取不能混成一个值。完整空集合可以证明“没有”，截断集合不能证明“只有一个”。

## 机制与选择

一个公共核心，两条 pipeline。 读取和执行共享身份、事实与语义规则；执行不消费渲染文本，也不依赖压缩后的树结构。

模型仍使用 Computer → App → Element。 不新增让模型选择 AX、UIA、AT-SPI、PID、事件注入或焦点准备策略的参数。

## 验证及边界

Windows v5 增加 nativePointer，将原窗口图片和物理几何保留为不可变绑定，接通现有 App.click／scroll／drag。Python 继续决定路线与前台辅助；原生只提供就绪证据、获准的窗口准备、连续鼠标事件及不可取消的配对释放。不要求 UIA 树、不增加模型方法、不恢复旧前台，也不在效果不明时重放。几何变动后需显式重读；被拖动窗口的原生 capture 允许在同一固定轨迹内移动自身。

实施细节见 SDD 第 50 节。已接通及可移植机制验证不等于 Windows 实机可用；元素指针、桌面视觉输入、组合编辑器、启动及本系统多工具包验收继续保留为后续目标。默认 Computer 已切至 v5，历史切片中的默认 v3 描述仅对应当时提交。

原件 `cua-programmatic-toolkit:docs/proposals/v5-execution-backend.zh-CN.md`。 版本 `a5cf4d9fa478b9db645b808e3688f8dd6a94097b`。 内容摘要 `d826af91c4335559`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/a5cf4d9fa478b9db645b808e3688f8dd6a94097b/docs/proposals/v5-execution-backend.zh-CN.md)

[同月目录](INDEX.md)
