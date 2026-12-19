---
topics: ["window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/macos-ax-read-fallbacks-20261023.zh-CN.md", "document-revision:c6c5bafc18b197c456f72884970dfb6d5386d018"]
---

# [macOS] macOS AX 采集降级与附着浮层发现验收

研发或验收记录。日期 2026-10-23 采用来源文件或批次日期。

本轮针对 Loupe 对照中发现的五类采集缺口。基于 main 的工作区源码实施，基线 HEAD 为 d001ca62068c1fe591561221188da47ec7d6f922；保留工作区已有改动。

属性采集 · 批量接口整体失败或返回错位数组后，所有字段一起不可用 · AXAttributeReader 在原期限内改用每字段一次的普通 getter；保留原始批量状态与实际字段 API。正常的单槽错误不扩散成重读，失效对象不换机制探查

## 机制与选择

关系采集 · 计数／分页接口失败就停止分支 · AXRelationReader 可用一次普通属性 getter 获取关系；保留真实数组／单对象类型及失败来源。元数据查询不因此加载无界数组

## 验证及边界

从当前源码独立构建驱动，SHA-256：4230b97c725384e0c797604396efe1ff47abb9bd73b1fc66875f83aaab204c1e。226 个原生源文件在构建和验收后无漂移；SDK 实际加载仓库的 src/_init_.py。

7 组 Swift 机制测试通过：AXAttributeReader、AXAttributeProfile、AXRelationReader、AXFactEncoding、NativeRelationPages、NativeObservationEncoding、AXNativeValueEncoding。覆盖预算耗尽、错位批量结果、单槽错误、关系 API 降级、读取中数量变化、续读身份和原生值编码。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/read/macos-ax-read-fallbacks-20261023.zh-CN.md`。 版本 `c6c5bafc18b197c456f72884970dfb6d5386d018`。 内容摘要 `4b29ec1ed193076c`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/c6c5bafc18b197c456f72884970dfb6d5386d018/docs/archive/acceptance/2026-10/read/macos-ax-read-fallbacks-20261023.zh-CN.md)

[同月目录](INDEX.md)
