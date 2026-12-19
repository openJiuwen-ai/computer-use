---
topics: ["verification"]
sources: ["cua-programmatic-toolkit:docs/status/v5-implementation.zh-CN.md", "document-revision:ed911c3e4b7b535fbd04123ca29c923531fa85ee"]
---

# v5 实施与验收账本

研发或验收记录。日期 2026-10-20 采用Git 提交日期。

源码 4e8632faab355fb9573bc83bd72f986f276c5e10，Git tree 232e9d756b2253c7a6f07532320be338ada3cbd8。原始 AX 信息和对象仍留在驱动；采集 profile、字段含义、坐标格式、压缩保护在 Python。

五字段为 AXRowIndexRange、AXColumnIndexRange、AXRowCount、AXColumnCount、AXIndex。有效单格／合并范围与原名称和值同处一行；原始零基范围保留。未知／失败不猜坐标，空值与零值不省略，位置不是可输入性声明。

## 机制与选择

b00d9a0 [read] 将路径续页的事实复用放在公共 Python NativeGraph。先用现有关系接口取得身份，仅对含未知对象的页面批量补充字段；不同关系共享对象缓存，尾页按实际目标数分配节点额度。旧观察来源、完整候选范围、歧义、节点／时间预算及同操作内执行保持原合同，两次采集之间列表变化会拒绝匹配。未改模型 API、原生生产代码或输入路线。实现见 SDD 12.7。

同一 Ubuntu／X11 300×3 双窗口表格链通过：GTK 68.964→48.702 秒，7849→169 RPC；Qt 80.869→67.856 秒，8445→165 RPC。这些是该用例的单次对照，不是所有应用的时延保证。可见内容、远处选区、表格前缀、原数字引用、查询目标和窗口边界检查全部通过；GTK 1629、Qt 2188 次采样无前台、键盘焦点、鼠标、按键和值变化。首版直接批量取每种关系时反而变慢；128 项批次的中间版本在 Qt 上仍有回退，均保留在证据中，最终通过上述事实复用、512 项有界批次和尾页修正后才取得改善。

## 验证及边界

macOS 普通 Computer() 完成固定窗口选择、指定控件替换、路径、Return 提交、原生动作及 30000 单位的不可变文字读取。300 按钮夹具在正常与不规范两种模式下都通过数字引用、128／128／44 分页、原生回调、重排失效和桌面不变检查；正常模式走锚定名称，不规范模式保留 effect=none 的包装层拒绝，再操作已观察的 button。

冷启动也通过公开 Computer().app(...).read() 验证：只启动独立夹具一次，保持同一实例／工作窗口，第二次显式 read 取得文字与图像，已运行时再请求启动未生成新进程，前台不变。第一次窗口图因启动期间几何尚未稳定而返回 image: stale_target；最初要求首次必有图的夹具因此失败。后续验收保留第一次缺口，要求同一窗口第二次读取成功，未用重复启动或放宽生产几何检查修补；不能将此记录写成“任意首次观察必定完整”。

原件 `cua-programmatic-toolkit:docs/status/v5-implementation.zh-CN.md`。 版本 `ed911c3e4b7b535fbd04123ca29c923531fa85ee`。 内容摘要 `dc266a7ce7795ba6`。

[查阅来源文件](https://gitcode.com/xutuo/cua-programmatic-toolkit/blob/ed911c3e4b7b535fbd04123ca29c923531fa85ee/docs/status/v5-implementation.zh-CN.md)

[同月目录](INDEX.md)
