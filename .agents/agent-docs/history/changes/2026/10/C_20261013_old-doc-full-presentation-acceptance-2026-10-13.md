---
topics: ["window-observation"]
sources: ["cua-programmatic-toolkit:docs/research/observation/full-presentation-acceptance-2026-10-13.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# full 无障碍展示优化与多应用对照

研发或验收记录。日期 2026-10-13 采用来源标明的日期。

修改前通过公共 SDK 读取六个已运行窗口，保存解码后的 NativeFacts、显示编号到 node token 的映射、协商能力、完整文字及窗口截图。修改后用同一批事实和相同编号重新归一化、投影、核对字段并渲染，不重新读取系统来计算收益。

工具：v5-full-presentation.py。示例：

## 机制与选择

第三轮在已拆分的管线上实施压缩，依据是逆向记录第 9.3 节。复用了“重复静态文字”“连续文本区间”机制；没有照搬 substring 删除、图片 URL 省略或将独立链接改成不可操作的普通文字。具体规则见读取设计。

本轮从“最终给模型什么”重新组织默认输出，依据仍是已保存的 Codex 静态逆向与真实 UI 对照。实现与 test_compact_observations.py 的 18 个专项测试均在公共 Python 层，原生驱动、动作路由和输入校验没有改动。

## 验证及边界

新增 17 项机制测试，包括三平台原始字段映射、完整等价／子串反例、数值与开关反例、共享标签、嵌套折叠、长值预览、未知状态、动作歧义和文本记法可逆性。最终全套 1,491 项，20 项跳过，0 失败；历史投影、Unicode、SDK 和协议 goldens 未改。257 份文档的链接／锚点、Skill／API 一致性、执行与展示架构边界检查通过，三端 Skill 也通过 skill-creator 校验。完整回归记录为 .artifacts/full-compression-20261013/tests-final.log。

目录包含 replay/、extra-before/ 的同事实前后文本与字段核对，live/、live-extra/ 的 8 应用原始事实／截图，repeated-probe/ 新折叠引用回读，codex/ 的 4 应用输出和 comparison.json。全部真实界面数据被 Git 忽略，不写入仓库。公共 Python 规则覆盖三端夹具；实机 GUI 验收仍仅为 macOS。所有自建读取连接结束后关闭，临时 keep-awake 随任务清理。

原件 `cua-programmatic-toolkit:docs/research/observation/full-presentation-acceptance-2026-10-13.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `d8efac1580e22351`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/research/observation/full-presentation-acceptance-2026-10-13.zh-CN.md)

[同月目录](INDEX.md)
