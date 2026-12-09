---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/image-delivery-coordinate-transform-20261027.zh-CN.md", "document-revision:e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38"]
---

# 缩图交付与模型坐标回算

研发或验收记录。日期 2026-10-27 采用来源标明的日期。

2026-10-27。按用户明确要求，替换前一版原图提示方案。当前实现允许缩图，记录实际交付尺寸，输入时由后端回算坐标；不再输出 codex/imageDetail: original。

原生捕获及 App／Window 合成继续保留源 PNG、窗口身份、各源窗口贴图位置与原生映射。

## 验证及边界

68 项回归结束为 OK：67 通过，1 项未配置编译后原生 capture decoder 的测试跳过。覆盖真实 stdio 的 App／Window／桌面坐标、点击／滚动／拖动、相同像素新捕获、变化图片的同调用拒绝、字节转换来源、过期来源、显示空洞、输出边界、透明度、图片预算、说明及 OCR 矩形。

文档链接／API／Skill 一致性、现有架构检查通过。新增模块的 Ruff 检查通过；既有文件仅作所属修改，不整理仓库中的无关未提交内容。

原件涉及 阶段合同与实现、最小原生场景、真实任务：压缩后的腾讯会议截图、回归、版本与边界。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/image-delivery-coordinate-transform-20261027.zh-CN.md`。 版本 `e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38`。 内容摘要 `1cdf06d25c65892c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38/docs/archive/acceptance/2026-10/control/image-delivery-coordinate-transform-20261027.zh-CN.md)

[同月目录](INDEX.md)
