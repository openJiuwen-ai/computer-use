---
topics: ["input-routing", "window-observation", "verification"]
sources: ["cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-occluded-primary-semantic-20261027.zh-CN.md", "document-revision:9afcc2ed2c9917e719981bb0d1e73394d9757b85"]
---

# [Windows] Windows 被遮挡元素的主语义点击验收（2026-10-27）

研发或验收记录。日期 2026-10-27 采用来源文件或批次日期。

正式 main、默认三轮效果和53项主源码回归已闭合。保留另一个默认Button轮的oracle失败及Combo worker异常退出；本窄分支验收不代表整体GA。

本批只修复一类元素点击选路：Windows exclusive 下，原物理点确被另一个可见根窗口遮挡，但原元素已有可确认的 Invoke，或具有确认 Collapsed 状态的主 Expand。以前的物理优先会直接排除已就绪的语义路线；现在在原生只读证据和原主动作一致时，纯选择一次已有 Object 管线。没有在前台准备失败后补发，不通过原始动作列表强选 Invoke，也没有实现新的坐标点击或通用前台恢复。

## 机制与选择

原缺口属于候选生成／Strategy选择，不是已经派发后的重试。physicalWhenAvailableInExclusive 对普通元素 click 的原优先规则会在元素点不可达时仍压掉现成的 Object 语义。腾讯原时间 Combo 的完整动作有 Invoke、Expand、Collapse，而既有公共 action_for_intent(click) 的主动作是 Expand；只因 raw Invoke 存在而选择它，会改变原接口语义。

Windows adapter 在原点 hit 查询处生成 call-local typed occlusion：原窗口必须可见、启用、非最小化、非cloaked，位置在原窗矩形内；队列已知空闲、无鼠标capture、生命期跟踪可用，并且真实hit属于其他正常可见根窗口。只读查询不激活、聚焦、修改Z序或输入，也不据 foreign root 推 App 归属。只允许当前 inspection 实际返回的 opaque pointer id 将证据交给同一 target/within 的选择，不借旧合同。

## 验证及边界

原件本地保留；索引不表示原始树、截图或日志已上传。没有回写早期评分或用当前main重判旧闭合版本。

.artifacts/windows-write-ga-20261027/semantic-only-main-integration-r3/report.json、semantic-only-main-formal-build-r1/report.json、semantic-only-main-headless-validation-r1/report.json：正式整合、构建与53项当前源码回归。

原件 `cua-programmatic-toolkit:docs/archive/acceptance/2026-10/control/windows-occluded-primary-semantic-20261027.zh-CN.md`。 版本 `9afcc2ed2c9917e719981bb0d1e73394d9757b85`。 内容摘要 `de1cce19bd545080`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/9afcc2ed2c9917e719981bb0d1e73394d9757b85/docs/archive/acceptance/2026-10/control/windows-occluded-primary-semantic-20261027.zh-CN.md)

[同月目录](INDEX.md)
