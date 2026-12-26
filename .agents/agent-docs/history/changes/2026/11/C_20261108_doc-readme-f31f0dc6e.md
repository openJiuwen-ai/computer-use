---
topics: ["window-observation"]
sources: ["cua-docs:evidence/replay-200-20261108/p011-menu-observation-live/transparent-capture/README.zh-CN.md"]
---

# P011 全透明窗口截图与菜单漏交付

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

这一对照的写前目录并不相同。基线的前置工具最后还有 req29，已见 21、22。基线随后写前校验 req38 也见这两项，写后只有 23 被分类为新出现。自动观察重读原 Trash 根，返回 Put Back 及 436×319 的真实菜单原图。候选前置工具停在 req20，21、22 直到当次写调用的 req29 才被读到。现有 RelatedRead 在写执行体之前拷贝 App 缓存，用较旧目录判断变化，因此把 21、22、23 都列为“新观察到”。preferred 优先选择唯一 parentState!=known 的新候选 22。采集计划随后仍尝试其他候选，但未给原 Trash AX 根留采集机会。

建议让 related read 消费同一调用已取得的精确写前目录证据，无需再加一轮读取。原 action 窗口 AX 根及明确关联的附件应先用现有预算处理。无法证明重叠顺序时，交付可用且与动作范围相关的原始图，或分别交付可准确标记的原始图。通过窗口关联、采样时序和实际像素判断，无需按 Finder、窗口标题、尺寸或 AX 角色特判。P011 仍需在原 Trash 根证实菜单和可执行项，保留 AXShowMenu 的不确定回执。原生截图修复独立验收，相关读取排序由另一候选处理。

## 验证及边界

日志的 capture 响应只有 metadata，原因是 native/connection.py 为日志替换了 PNG 字段，实际 SDK 响应继续保留完整原生 PNG。公开文案明确落入合成器的重叠布局异常分支。该分支把第一个来源的 image.image 原对象放进 InterfaceImage，没有绘制画布或重编码。MCP prepare_image 在交付尺寸与原始尺寸相同时直接复制 PNG 字节。本次同一 capture ID、同一尺寸，两段旁路都成立。

WindowCapture.captureWindowOnce 验证精确身份、尺寸和时限后直接 PNG 编码。该边界缺失的是可见像素的判断。原生 onScreen 和 ownerForeground 是独立列表状态的采样。它们不能担保窗口确有绘制内容。SDK PNG 解码也只验证数据格式、尺寸和绑定，透明帧是合法 PNG。在这里把零 alpha 作为单次窗口截图缺失，可以保留正确的窗口身份和 AX、保留已完成的写入和其他窗口图像。全黑但不透明的画面、带透明边缘的弹层与有一个正 alpha 像素的窗口均应正常通过。原生采集 · Apple alpha 布局定义

原件涉及 失真边界、独立的观察调度问题、独立原生候选、实机复验与集成。

原件 `cua-docs:evidence/replay-200-20261108/p011-menu-observation-live/transparent-capture/README.zh-CN.md`。 内容摘要 `34257d6a06121a6d`。

[同月目录](INDEX.md)
