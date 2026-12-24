# 读层缺陷：几何恢复失败后退化成未压缩事实（2 MB 一次读）

## 现象

Finder 桌面窗口（67 个条目）在 macOS 上读一次 `view="tree"` 返回：

- **2,025,049 字符 / 10,929 行**（一次读即可吃满上下文预算）
- 渲染头明确写着：

```
Presentation fallback for 0: uncompressed collected facts
  (ValueError: "Geometry(Invalid(\"geometric recovery did not preserve a valid local layout\"))")
```

- 正文不是常规的元素行，而是逐元素的 JSON 事实（`"role"`, `"states.focused"`, `"supplements[0]"`…），每行一个字段
- 同时伴随 `Directory partial: attached surface discovery incomplete`、`AXError -25202`、`Window 0 tree partial: offscreen row cells not expanded`

## 影响

1. **单次读就能吃满上下文**：桌面这种最常见的窗口，一次读 2 MB，模型几乎无法继续任何任务。
2. **交付层优化全部失效**：文本里没有稳定的「引用 + 角色 + 标题」行，patch 的行级比对无锚点；四次读内容也完全相同，`unchanged` 与 `patch` 都无从触发。
3. **信任问题**：退化是静默的——只在头部一行提示，返回的成功状态与正常读没有区别，模型会照单全收这 2 MB。

## 已观察到的触发组合

- Finder，窗口为 `Desktop`（67 个条目，含多列视图与 side bar）
- 同一次读里既有 `Presentation fallback`，又有 `Attachment/目录面 partial`

## 待查

- `geometric recovery did not preserve a valid local layout` 的具体失败点（哪些元素/关系导致几何无法恢复）
- 为什么退化后走「未压缩事实」而不是「压掉几何但仍用元素行渲染」——缺少一档更便宜的降级
- 是否该设上限：退化渲染超过阈值（如 30 万字符）时改为分页/摘要，而不是一次性全量返回

## 建议的最小修复（待评审）

1. 为「几何恢复失败」准备**第二档降级**：保留元素行格式、省略几何字段，而不是退回逐字段 JSON。
2. 退化渲染加**体积上限与分页**：超阈值返回前 N 个元素 + `Showing X of Y` 游标，让模型按需继续。
3. 在交付层加一句**显式警告**：说明本次读是降级渲染、几何不可用、元素引用仍可用的范围。
