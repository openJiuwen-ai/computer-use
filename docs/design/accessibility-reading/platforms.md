# 桌面与移动端接入指南

[总览与进度](README.md) · [统一合同](contracts.md) · [公共验收](validation.md)

**适用范围**　当前仓库已有 macOS、Windows 和 Linux 驱动。Android 与 iOS / iPadOS 以下均为建议的后续实现。接入阶段必须记录实际授权、系统版本、运行方式和读写能力。可以先交付观察能力。没有经过验证的操作、跨应用访问、后台范围或视觉坐标能力不能由布局推断出来。

## 1　平台边界

平台负责采集和解释本机证据，公共管线负责关系推理、区域、视觉单元、信息增量、渲染和交付。平台只提供来源、状态、作用域、可用能力与坐标变换。避免写出“某应用中的某按钮就隐藏第一个子文本”之类逻辑。

**各端共用[五阶段运行架构](README.md)。** 平台在 Stage 1 解释本机事实，在 Stage 2 提供原生关系及能力证据。后续公共算法按源 ID 工作。设备已合并的内容按实际观察范围记录，不为凑齐桌面端的结构反向构造不可见子树。

按[工程效率实施指南](efficiency.md)分别测量设备采集、编码、传输、宿主规划和最终交付。记录驱动往返、字节、CPU、内存及滚动或焦点变化。移动端分开报告设备与宿主开销，注明设备型号、系统、连接方式、温控或省电状态。离线帧只证明宿主路径，不能替代设备性能验收。

| 公共事实 | macOS AX | Windows UIA | Linux AT-SPI | Android 候选 | iOS 测试快照候选 |
|---|---|---|---|---|---|
| 角色 | Role、Subrole | ControlType、LocalizedControlType | role、interfaces | 类、语义属性及可用能力 | elementType |
| 名称、值、说明 | Title、Value、Description、Help | Name、Value、RangeValue、Text、HelpText | name、description、Text、Value | text、contentDescription、hint、stateDescription | label、value、placeholderValue |
| 关系 | Children、Parent、TitleUIElement 等 | RawView、LabeledBy、表格及描述关系 | 父子和 relation set | 子节点、标签及遍历关系 | children 及明确可用的层次证据 |
| 操作 | 原生命令及目标 | 支持的模式与实际命令 | Action 和接口 | 已暴露的动作、ID、标签、参数 | 由实际测试执行端另行证明 |
| 状态 | Focused、Enabled、Selected、值 | IsEnabled、Toggle、Selection、焦点 | StateSet 和接口报告 | 输入焦点、读屏焦点、选中、勾选、可编辑 | isEnabled、isSelected 等已有属性 |
| 位置 | 位置、尺寸、屏幕点 | BoundingRectangle、屏幕物理像素 | Component 与提供者坐标 | 屏幕框、窗口框、放大及方向 | frame 与实际快照坐标约定 |
| 覆盖 | 属性读取质量、延迟行 | 缓存范围、虚拟项、文本范围 | 视口、总数、页 | 可访问窗口、虚拟节点和当前枚举范围 | 测试会话内实际取得的快照范围 |

此表用于找到候选数据。每种字段的含义、缺失语义与取值单位必须按实际提供者验证。例如应用名称、提示、可访问性描述、屏幕上可见的原文不能无条件互相填充。

## 2　新平台从哪里接入

以下清单防止仅修改平台枚举导致运行时进入错误的默认分支。先用现有三个后端验证协议行为，再新增一个明确支持的后端。新后端的名字、来源命名空间和可选能力应在协议评审中一次确定。

| 层次 | 现有文件 | 新增或核对 |
|---|---|---|
| 驱动与发现 | [os_adapter](../../../os_adapter)、[目录协议](../../../computer_use_engine/protocol/directory.py) | 会话、设备、应用实例、窗口或表面、范围选择、能力与版本。移动端可以由宿主连接目标设备，宿主 OS 不代表被测平台 |
| Python 事实协议 | [model](../../../computer_use_engine/protocol/observation/model.py)、[wire](../../../computer_use_engine/protocol/observation/adapters/wire.py)、[validation](../../../computer_use_engine/protocol/observation/validation.py) | `Backend`、`_SOURCES`、原生值类型、属性池、读状态、辅助对象、关系页与校验。测试合法帧和未知扩展 |
| Rust 帧入口 | [wire_value](../../../computer_use_engine/interaction/read/accessibility/src/wire_value.rs)、[facts/query](../../../computer_use_engine/interaction/read/accessibility/src/facts/query.rs) | 平台白名单、source 映射、对象种类、预算、未读和范围。当前只接收三个桌面平台 |
| 标准化 | [facts](../../../computer_use_engine/interaction/read/accessibility/src/facts.rs)、[macos](../../../computer_use_engine/interaction/read/accessibility/src/facts/macos.rs)、[provider](../../../computer_use_engine/interaction/read/accessibility/src/facts/provider.rs) | 当前的 portable 规则表分别处理 UIA、AT-SPI，新增分支须覆盖角色、文本单位、坐标、动作和声明。检查 `unreachable!` 及默认使用 point 或 UTF-16 的分支 |
| 编号与查找 | [references](../../../computer_use_engine/interaction/read/numbering/references.py)、[publication](../../../computer_use_engine/interaction/read/accessibility/src/publication.rs)、[绑定](../../../computer_use_engine/session/bindings.py) | 当前原生编号选择列举三个桌面平台。新增平台需验证会话、设备、表面、身份寿命、同名查找和旧对象失效 |
| 几何与视觉 | [geometry](../../../computer_use_engine/interaction/read/accessibility/src/geometry.rs)、[publication/view](../../../computer_use_engine/interaction/read/accessibility/src/publication/view.rs)、[图像坐标](../../../computer_use_engine/session/image_coordinates.py) | `visual_bounds` 的特定比较当前只承认两类桌面屏幕坐标。新增显式空间合同、截图变换与失效验证，不能冒充桌面单位 |
| 交付与回放 | [回放入口](../../../tests/manual/observation_replay.py)、[回归目录](../../../tests/regression)、[参考客户端](../../../computer_use_agent/history.py) | 同一帧可在宿主离线回放，真实能力和公开操作提示一致，覆盖裁剪、重启与隐私 |

**新增平台最低合同**

1. 协商平台、提供者、设备或会话、范围、协议能力、采集限制。旧端不理解新增平台时清楚报告协议不兼容，已有桌面帧继续可读。新增可选字段只在支持时发送。
2. 每次观察给出捕获标识、时间区间、表面、根、对象和关系。当前 wire 顶层字段有严格校验。新增空间或设备信息先定义版本与允许的传输位置，同步 Python 和 Rust，不能直接塞入任意顶层字段。
3. 用明确的原生来源将角色、文字、操作、状态、关系、几何、覆盖、保护映射到 P1。保留平台扩展，不把未知字段自动展示为一长串诊断。未支持的操作只影响该路线。
4. 绑定区分可长期解析、仅本次快照可用、需重新解析及不可执行。列表复用后应重新验证真实身份。无持久证据时通过原有刷新或明确失效机制处理，不能按位置替换旧目标。
5. 平台范围和配对能力只在其所属模块判定。公共布局不能为了移动端新增条件而要求桌面端也提供相同属性。
6. 用同一组标准场景比较规范化断言、视图语义和真实能力。故意提供未支持字段、部分帧、越界引用、重复身份、超预算、取消与断连。对协议错误与有效但不完整的观察给出不同结果。

## 3　桌面执行清单

### macOS AX

入口为 [NativeFactCollector](../../../os_adapter/macos/Sources/Read/NativeFactCollector.swift)、[AXRelationReader](../../../os_adapter/macos/Sources/Read/AXRelationReader.swift)、[被动单元格](../../../os_adapter/macos/Sources/Read/AXPassiveRowCells.swift) 和 [AXActionCatalogue](../../../os_adapter/macos/Sources/Read/AXActionCatalogue.swift)。

- 区分标题、描述、值、文本片段、选区和原生标题关系。保留 `AXTitleUIElement` 与反向关联的方向、来源和完整性。AX 菜单、排序、独立默认按压和自定义动作分别验证。
- 保留表格未物化行、窗口内容恢复、后台与首读证据。读取不能为推断布局主动展开或滚动。多个屏幕点到图像像素的变换按实际采集记录验证。
- 实测覆盖系统设置左右列、Finder 同名内外目标和多列表头、活动监视器密集表格、WebKit 表单、Chromium 首读、同框工具栏和零宽文字。对照激活、遮挡和非前台。记录前台应用、焦点、滚动、窗口层次与用户输入。
- [ ] AX 实采、配对和读后操作证据 ______　驱动摘要 ______　限制 ______

### Windows UIA

入口为 [NativeRead](../../../os_adapter/windows/Sources/Read/NativeRead.cs)、[缓存](../../../os_adapter/windows/Sources/Read/NativeReadCache.cs)、[关系分页](../../../os_adapter/windows/Sources/Read/NativeReadRelationPaging.cs)、[文本](../../../os_adapter/windows/Sources/Read/NativeReadText.cs) 和 [映射](../../../computer_use_engine/interaction/read/accessibility/src/facts/provider/windows.rs)。

- 保留 Raw View 关系和独立的 Control、Content 信号。微软区分了这些视图的范围，参见 [UI Automation Tree Overview](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-treeoverview)。不以单一视图过滤替代公共的内容价值判断。
- 分别保留 Invoke、Toggle、Selection、ExpandCollapse、Value、RangeValue、Grid、Table、Text 等可用模式的具体作用，区分读取模式与支持命令。保留 Text Range 对文字的贡献，避免为每段辅助范围制造独立按钮。
- 采集计算器、WPF 复选框、资源管理器多列和虚拟列表、浏览器表单、菜单与对话框。改变 DPI、跨显示器、窗口位置、边缘裁剪和滚动。核对是否有新增跨进程查询、窗口置前或虚拟项物化。
- [ ] UIA 实采、配对和读后操作证据 ______　系统及 DPI ______　限制 ______

### Linux AT-SPI

入口为 [native_facts](../../../os_adapter/linux/src/computer_use_linux/read/native_facts.py)、[表格视口](../../../os_adapter/linux/src/computer_use_linux/read/native_table_viewport.py) 和 [映射](../../../computer_use_engine/interaction/read/accessibility/src/facts/provider/linux.rs)。

- 分开解释 Text、EditableText、Action、Selection、Table 和 Component 的支持情况。按 [AT-SPI 关系类型](https://docs.gtk.org/atspi2/enum.RelationType.html) 核对标签和描述关系，按 [Component](https://docs.gtk.org/atspi2/iface.Component.html) 核对位置接口。未证实的提供者单位不能直接当图像像素。
- 测试文件列表中图标、名称、行和单元格不同的接收者。区分 visible、showing、滚动范围外、未读外部父引用及页内缺口。保留页的实时顺序语义。
- 记录桌面环境、会话类型、缩放、应用工具包、总线往返和异常。对 GTK、浏览器及另一种可用工具包分别采样。
- [ ] AT-SPI 实采、配对和读后操作证据 ______　环境 ______　限制 ______

## 4　移动端开发路径

### M0　先定边界，再做适配

为每个平台建立一张能力表，列清授权来源、可读应用与窗口、能否获得完整树、截图是否可用、是否能读后台、对象是否可持续解析、有哪些动作和限制。实测后按观察、细读、图像、操作逐项开放。只读快照可以独立验收。平台未交付真实操作能力时，不在正文中承诺可以通过该对象派发。

建议第一步在宿主侧回放脱敏快照，沿用公共 Rust 引擎。设备侧只采集和编码。先验证协议、延迟和隐私，再决定是否需要设备侧计算。这是部署建议，不要求将 Python 或整套桌面 SDK 移植到设备。

### M1　Android 候选实现

- 在受控测试环境或用户明确启用、具备必要能力的服务中读取。服务检查窗口内容需要对应配置，见 [Android 无障碍服务指南](https://developer.android.com/guide/topics/ui/accessibility/service)。按真实可用窗口和层级报告，不能推定任意后台应用可读。
- 以 [AccessibilityNodeInfo](https://developer.android.com/reference/android/view/accessibility/AccessibilityNodeInfo) 的实际字段和版本能力为准。采集文字、含义描述、提示、错误、状态、选区、集合位置、动作列表、父子与标签边。标签接口按 API 级别处理多目标和旧单目标情况，不假设两方向必然同时报告。
- 分离 `isFocused` 与 `isAccessibilityFocused`。区分点击、长按、设置文本、滚动方向、展开及带标签的自定义动作。系统声明的操作、SDK 能调用的操作及执行结果分开登记。
- 区分窗口坐标和屏幕坐标。`getBoundsInScreen` 可能包含系统放大与偏移，`getBoundsInWindow` 有独立适用版本和坐标语义。记录窗口原点、显示屏、缩放、方向和截图基准，避免对已经变换的框再次缩放。找不到可信变换时只做同空间布局。
- 测试 View、合并语义的 Compose 界面、WebView、虚拟列表、输入法、分屏、放大与系统弹层。公开层次已合并时使用可得语义。不能捏造没有返回的内部子对象。

### M2　iOS / iPadOS 候选实现

- 首条路线建议使用授权的自有应用 UI 测试会话。通过 [XCUIAutomation](https://developer.apple.com/documentation/xcuiautomation) 的 [XCUIElementSnapshot](https://developer.apple.com/documentation/xcuiautomation/xcuielementsnapshot) 获取实际能观察到的属性和后代。自有应用内可另提供带明确来源的无障碍语义。两种来源不能默认拥有相同权限和生命周期。
- 按 [XCUIElementAttributes](https://developer.apple.com/documentation/xcuiautomation/xcuielementattributes) 核对 elementType、label、value、identifier、frame、选中和启用状态等字段。identifier 可作来源线索，不能单独证明跨帧身份。标题、实际值与占位分开。测试查询成功不能推导原生命令目录完整。
- 测试会话的查询句柄与已捕获快照分离。动作和真实接收者需要执行端能力证据。只有合并后元素时保留其完整内容，只有快照时明确观察范围。不得将应用内或测试会话访问能力扩展成任意第三方应用的后台读取承诺。
- 记录窗口、场景、方向、显示比例、截图裁剪、内容区域和安全区。坐标由采集端提供可验证转换，避开已计入偏移的重复扣减。旋转或场景切换后使旧图像定位失效。
- 覆盖 UIKit、SwiftUI、网页、动态字体、滑动操作、弹窗、键盘遮挡、分屏与列表复用。列表项有独立尾部按钮时保留它的接收者。尚未显露的滑动操作仅在实际有声明时报告。

### M3　两端共用场景

| 场景 | 变化 | 通过条件 |
|---|---|---|
| 设置开关 | 展平为一个已合并节点或拆成标题与开关 | 同一含义，保留实际能执行的那个对象 |
| 消息卡片 | 行可点，尾部有更多菜单或自定义动作 | 能区分打开记录与操作尾部按钮 |
| 旋转和字体放大 | 横排变上下排，长标题跨行 | 归属不变，旧坐标不继续使用 |
| 滚动复用 | 同一屏幕位置从记录 A 换成 B | 旧引用不能无证据投向 B，保留可用刷新入口 |
| 输入法和密码 | 键盘弹出、遮挡、焦点切换 | 不混淆输入焦点和读屏焦点，正文、追踪和回放不泄露受保护内容 |
| 多窗口及弹层 | 两个同名按钮、底部面板或系统对话框 | 表面明确，不跨层合并，权限受限只影响相应区域 |
| 无树或部分树 | 自绘内容、隐藏、权限变化、连接中断 | 保留合法观察和可用图像路线，说明缺口，不伪造完整结果 |

## 5　单平台进度卡

每个目标端复制本段，分别登记模拟器和真机。系统版本差异必须在证据中可查。

- 平台 / 提供者 / 授权方式 ______　设备 / 系统 / 框架 ______
- 当前公开能力 ______　已知不支持 ______　未验证 ______
- [x] M0 作用域、授权、协议版本和脱敏样例完成。[快照合同](mobile-snapshots.md)
- [ ] 帧解析、非法输入、能力协商及原有三端兼容回归通过。快照帧和三端兼容已测，设备能力协商待接入。
- [x] P1 事实、坐标转换和 P3 关系有原始来源。[快照合同](mobile-snapshots.md)
- [x] P2 / P4 相同语义、不同树形的等价对照完成。[相同语义的合并、并排及折行](../../../tests/regression/accessibility/test_mobile_layout.py)，限快照。
- [ ] P5 绑定、重启、裁剪、历史、位置变化及失效验证完成。______
- [ ] 模拟器或实验环境的实收证据完成。______
- [ ] 真机上的正常、受限、断开、重连、耗时、内存和干扰证据完成。______
- [ ] 已按五阶段分别完成适用的 E1–E8 结构检查和性能预算表，区分设备、连接、宿主和模型实收。______
- [x] 对已提供的操作逐项完成独立效果见证。未提供操作的版本只声明相应读取范围。[快照合同](mobile-snapshots.md)，本版只提供受控快照读取。
- [ ] 公开范围、已知限制、回退构建和维护人员均已登记。______
