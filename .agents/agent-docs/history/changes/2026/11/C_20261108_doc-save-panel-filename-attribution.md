---
topics: ["input-routing", "performance"]
sources: ["cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/evidence/independent-actor-witness/save-panel-filename-attribution.zh-CN.md"]
---

# D16-038 保存面板文件名输入的长延迟

研发或验收记录。日期 2026-11-08 采用来源文件或批次日期。

实际 actor 在 bbc5ba2ee61f516347b1c4dbcd0660eb664c7097 上调用了 qgis.type_text("river_buffer_landuse.gpkg")。e63 的原生 key_sequence Req2034 保留当前 Save 面板窗口目标，固定 presenter PID 78765／host CG 5597 和远程事件接收者 PID 79006／event CG 5598。原生事件对均使用 CGEvent.postToPid，没有真实全局键盘。e61 通过同一服务的 Go To sheet 输入 81 个标量，另取为同轮对照。窗口、接收者和查询方式的差异都应保留在分析中。

测量 · e63 Save 文件名 Req2034 · e61 Go To 路径 Req1977

## 机制与选择

BuildNativeKeyboardRoutePass 只为经证明的本地、无 Web、同一键盘表面的非约束窗口操作启用现有平面投影。远程视图服务的 e63/e61 都走 legacy，每个标量调用前检查一次，另有一次入口检查。Req2034 的 26 次计数与代码吻合。文件名是窗口范围插入，没有 Element 绑定或 / 开头，因此不能启用 Save As 名称字段向 Go To 的专用延续。现有 App 附属编辑器延续也只接收同一 App 的本地表格接收者。 BuildNativeKeyboardRoute.swift · NativeKeyboardUnit.swift

每次新按下经 InputPacing.validate 让出主队列并检查取消，调用 validateOriginal。它执行 NativeKeyboardUnit.validateReceiver 的边界检查、接收者快照和持续性判断，随后验证原进程存续和精确接收者焦点。NativeUnitBoundary.checkConditions 在该路线重新运行 inputBinding(node=null)，其 inputScope 调用 applications.windows(... purpose: .inputValidation) 构建完整 .catalogue 再判定阻塞。按下后才做 AX settle 和同一路线释放。

## 验证及边界

若诊断确认 catalogue 扫描主因，先尝试单条机制内的批量事实查询。对已明确绑定的远程 view service 保存名称字段，复用现有 NativeApplicationReader.inputBoundary 的必需原表面、现存模态线索和实时窗口关系。把父窗、目标和可能的阻塞 sheet 一次带回给该标量的边界判断，省去浏览普通文件内容和生成展示字段。现有平面 keyboard 投影故意将 modal/unknown 转到完整判定，此处不扩张其资格。要求同一 presenter、服务进程寿命、原 host/event 窗口、当前确切焦点及已知模态链均得到确认。

可先在候选构建的观测模式同步比较投影和旧边界对原对象、blocked 集合、身份和状态的判定，随后才在候选实际派发。对照需包含无变化、目标字段被换成同窗兄弟、Go To 打开或关闭、出现直接或未知归属模态、服务退出或窗口被替换。保留每个新按下前的真实检查、InputPacing 的主队列让出及取消检查。明确让操作员在自有测试窗口中接管焦点，或向这次任务发真实取消，验证已派发前缀与配对释放，剩余字符不进入其他字段，且无重放。基线 NativeOperation.check 明确提供期限和请求取消，前台借用责任记录外部活动供归还使用。

原件 `cua-docs:evidence/replay-200-20261108/tasks/D16-038/attempt-001/evidence/independent-actor-witness/save-panel-filename-attribution.zh-CN.md`。 内容摘要 `e22c91972e7057c8`。

[同月目录](INDEX.md)
