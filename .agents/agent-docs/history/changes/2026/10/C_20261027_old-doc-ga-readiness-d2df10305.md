---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/status/macos-ga-readiness.zh-CN.md@e4bb8a1943c3", "document-revision:e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38"]
---

# [macOS] macOS GA 发布验收

研发或验收记录。日期 2026-10-27 采用来源标明的日期。

2026-10-27 最新源码随机调查完成，仅记录；不能由本轮批准GA。 固定 916bed7 工作区及 f86a0b5d…，在exclusive／前台辅助1的独立源码MCP抽取三个本地OSWorld适配任务和Preview、Chrome、Notes、LabPlot。Writer转表、Calc排序均需公开恢复后才保存正确；销售任务的总额、环比、Total图已核验，Growth图未做；LabPlot保护既存未保存工程，仅观察。新增CONTROL-035／036／037及READ-016／017五项暂定P2，分别是段落按键、popup点击、范围字段部分输入、名称查询和观察预算，具体根因与重复稳定性继续待定位。

2026-10-27 CONTROL-034 已复现的准备旧几何机制修复，原任务实机通过；整体 GA 未由此通过。 最终 f86a0b5d… 先完成通用旧失败／新成功对照：旧流程在准备移动原窗口后仍用旧点终检、刷新前拒绝；新流程保持原window身份，准备后刷新原element的mapping／point再检查。坐标请求仍保持原指定点，已ready且几何不变不新增查询，没有输入／激活重试或不确定重放。直接生产准备／派发验收的静止、移动原窗和移动原元素三例各正确产生一次原对象mouseDown；原对象移除、另一窗口取得key上下文两例正确拒绝且两代对象均无鼠标，所有保护区和其他自有进程保持。

## 机制与选择

同一 AppKit 窗口在启动动画中，WindowServer 采样的宽度短暂为 438、442 点，随后稳定为 440 点；同一时段 ScreenCaptureKit 的窗口描述为 440 点。原生捕获因此拒绝发布不一致的图像坐标映射。六次独立冷启动中三次首次截图失败，而后续读取成功，证明这类失败不能等同于窗口不存在或截图能力永久不可用。

公共 Python 读取管线现在会在目录重新确认原窗口范围后，为 stale_target 截图失败使用既有的一次刷新额度，重新采集树与图像。它沿用原截止时间；权限错误、未知范围、窗口关闭不触发此恢复；持续变化仍返回明确缺口。输入路线、旧截图坐标与原生窗口身份校验均未放宽。实现位于 src/observation/app.py，合同测试覆盖成功恢复、持续变化、未确认范围和关闭窗口。

## 验证及边界

冻结在 92c3753a 的 Numbers ReAct 任务 run-172608 仍未通过：600 秒、78 次工具调用、7 次工具错误、6 张图片。指定目录最终有 Excel，源 CSV 不变；实际公式结果为 37／24／32／93，但导出保留了表格标题，导致数据整体下移一行。独立评分仍按原 A1:E5 要求判失败，未放宽条件。全部调用已审阅，并与公式阶段截图和导出 XML 对照。

任务中模型一度把 B3 的 ref 20 当作 D3，后根据树中 Row／Column 恢复为 3；最终导出原数据未变，但不等于全程没有误操作。公式 editor 在输入 = 后重建为独立窗口，旧引用准确以 partial 停止；模型耗费多次查询后才读取窗口 12。保存面板最初沿用同名旧目录，模型未核对完整路径就替换了旧测试产物，后经打开面板确认目标文件缺失、跳转准确目录并重新导出。后半程 115 字符路径输入及直接 App Return 成功。第一步使用 os.path.exists，违反本任务“只通过 GUI”的约束，虽然未读取表格内容，也不能记作纯 GUI 通过。

原件 `cua-programmatic-toolkit:docs/status/macos-ga-readiness.zh-CN.md@e4bb8a1943c3`。 版本 `e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38`。 内容摘要 `87ab52e24e7c44e1`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/e4bb8a1943c3040d0b0bed16e4e715fcd5c95a38/docs/status/macos-ga-readiness.zh-CN.md)

[同月目录](INDEX.md)
