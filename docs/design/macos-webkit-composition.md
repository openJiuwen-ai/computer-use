# WebKit 单行输入框的活动预编辑

[阶段验收 W1](next-stage-results.md) 将最终正文、保存次数和输入法提交分开核实。对已在组合的目标，`App.type_text("湖", window=...)` 和 `Element.type_text("湖")` 都应替换整段预编辑。当前定向编辑能保存预期的字段值，仍不能承诺网站收到等价的组合提交。SDK 在这种情况下返回 `dispatched`，并注明字段值是否匹配以及提交未确认。

## 为什么按光标位置插入会错

Apple 将 [markedRange](https://developer.apple.com/documentation/appkit/nstextinputclient/markedrange%28%29) 与 [selectedRange](https://developer.apple.com/documentation/appkit/nstextinputclient/selectedrange%28%29) 分开报告。[设置预编辑](https://developer.apple.com/documentation/appkit/nstextinputclient/setmarkedtext%28_%3Aselectedrange%3Areplacementrange%3A%29) 时，选区可以收起在标记末尾。测试先将 `Seed` 变为 `S拼音eed`，标记从 1 开始，长度为 2。光标在 3 时，旧版本按光标插入得到 `S拼音湖eed`，还会按这个错误预期确认成功。进程内调用原生输入客户端得到 `S湖eed`。

窗口输入另有一个独立问题。在四次对照中，应用报告的焦点窗口正确，`AXFocusedUIElement` 却都返回 `-25212`。窗口内目标框同时报告本地焦点、原窗口和有效标记。此时定向按键能让页面收到按下和释放，但未触发实际编辑。已绑定的元素可以直接找到该框。

## 仅补足当前编辑器和标记范围

1. [选择路线](../../os_adapter/macos/Sources/Control/InputContext/Passes/SampleNativeInputRoutes.swift)时，指定窗口的普通插入优先复用一致的焦点报告。仅在应用级焦点元素缺报或不支持、焦点窗口仍匹配时，才在[原窗口内查找](../../os_adapter/macos/Sources/Control/NativeHostedKeyboardFocus.swift)。已有冲突报告、权限或通信错误均不能当作缺报。
2. 查找限制为 48 个宿主节点、深度 12 和 45 毫秒软预算。到达网页文档后，只检查文档选区两端是否归属同一对象。若该对象为静态文本，通过 `AXEditableAncestor` 定位可编辑控件。候选仍须具有本地焦点、正确的窗口归属和有效标记。省去遍历整页，页面其他内容增多不会挤占宿主节点预算。
3. [范围插入](../../os_adapter/macos/Sources/Control/NativeWebKitRangeInsertion.swift)只在合格的 WebKit 普通单行框内使用该框的 `AXTextInputMarkedRange`。标记必须非空，位于正文内，起止位置不得拆开 UTF-16 代理对，并覆盖当前选区。派发前重新核对原编辑器、窗口、提供者、正文、选区和标记。缺少所需证据时保留原有合法路线。一旦编辑可能执行，即使结果未确认也不再补发按键或重放。
4. [WebKit 范围编辑](https://github.com/WebKit/WebKit/blob/WebKit-7620.1.16.11.8/Source/WebCore/accessibility/AccessibilityObject.cpp#L2351-L2379)与[原生输入客户端](https://github.com/WebKit/WebKit/blob/WebKit-7620.1.16.11.8/Source/WebKit/WebProcess/WebPage/WebPage.cpp#L6341-L6358)经过不同入口。测试中前者触发普通 `insertText`，`compositionend.data` 为空。后者触发 `insertFromComposition`，组合结束数据含“湖”。因此即使文字完全匹配也保留提交未确认。依赖组合回调的页面需要独立验收。

## 试验与边界

本地 WebKit 测试表单在独立 macOS 15.2 来宾中运行。每组单独统计，原生对照在应用进程内调用 `NSTextInputClient`。归档位于阶段证据库的 `replays` 目录。n44 驱动 SHA-256 为 `c3ffb6af0d62f24d7faeb6d86e69205758a6a82f2a476e8ba79e270983985a7a`。

| 对照归档 | 观察 |
| --- | --- |
| `witnessManualMark37` → `nativeMarkAX58` | n37ap → n44。标记末端光标和选中标记两种情形，指定窗口的正确保存从 0/2 到 2/2，已有元素保持 2/2。n44 共 7 个 SDK 场景与 1 个原生对照，各保存一次，未误写邻框、未切前台。目标活动预编辑的 4 个 SDK 场景各一次范围编辑，组合提交 0/4，原生对照 1/1 |
| `witnessMarkWide57` → `witnessMarkWide58` | n53mk → n44。相邻列表增加到 80 行，指定窗口从 0/2 到 2/2，已有元素保持 1/1。SDK 期间独立前台 84 次按键及 581 次采样符合预期 |
| `witnessMarkFocused58` | n44 前台和遮挡对照，7 条 SDK 操作正文均正确。5 条目标活动预编辑均只记已派发，提交回调 0/5，原生对照 3/3。SDK 期间独立前台 95 次按键及 925 次采样符合预期 |
| `witnessMarkVeto58` | n44 的 3 条 SDK 操作均尊重页面 `beforeinput` 否决。2 条目标预编辑均结束组合并保留 `S拼音eed`，各一次编辑，回执未确认。原生对照先删除预编辑再遭否决，剩下 `Seed`。另一条普通输入的按下和释放均为“湖” |
| `witnessMarkPolicy58` | 无活动标记的 n44 对照 5 条。普通窗口插入得到 `S湖eed`，`keydown` 和 `beforeinput` 各否决一次，只读框的窗口与元素操作均未改值。五条都收到一对“湖”按下和释放，回执只记已派发。遮挡下独立前台 96 次按键及 693 次采样符合预期 |

`nativeFocusCost54` 和 `nativeFocusCost56` 分别测量单独的 AX 探针。在小页面上，扫描整窗读取 24 个节点、62 次查询，改用宿主和选区两端后为 11 个节点、30 次查询。九组各重复五次，组内中位数约从 2.85–4.95 毫秒降至 1.17–2.38 毫秒。实际调用另查可编辑祖先、焦点、标记与归属。软预算不能中止已发出的查询。在原生 AppKit 表单的前台与遮挡对照中，0、20 和 120 行共六组均已报告焦点，无需额外查找。

## 能否改用另一种提交入口

Apple 的 [NSTextInputContext](https://developer.apple.com/documentation/appkit/nstextinputcontext) 与激活的 [输入客户端](https://developer.apple.com/documentation/appkit/nstextinputclient/inserttext%28_%3Areplacementrange%3A%29) 通信。WebKit [先交给输入法解释按键](https://github.com/WebKit/WebKit/blob/WebKit-7620.1.16.11.8/Source/WebKit/UIProcess/mac/WebViewImpl.mm#L4536-L4558)。若已处理，就不会再生成一组键盘布局命令。进程内测试夹具可直接对自己的客户端调用 `insertText`，这项调用需要接收端配合。

`witnessMarkOps60` 仅比较原生机制。6 条都在同一独立 WebKit 表单，未调用 SDK。

- `AXSelectedText` 在普通选区和已选预编辑上均报告可写，写入返回成功。两次都没有输入事件，正文与标记保持原状。对应的 [WebKit 设置入口](https://github.com/WebKit/WebKit/blob/WebKit-7620.1.16.11.8/Source/WebCore/accessibility/mac/WebAccessibilityObjectWrapperMac.mm#L2666-L2670) 在[基类](https://github.com/WebKit/WebKit/blob/WebKit-7620.1.16.11.8/Source/WebCore/accessibility/AccessibilityObject.h#L446-L456)中为空实现。
- [AXTextOperation](https://github.com/WebKit/WebKit/blob/WebKit-7620.1.16.11.8/Source/WebCore/accessibility/AccessibilityObject.cpp#L1020-L1055) 在普通选区写对一次。另两次直接使用目标的 `AXTextInputMarkedTextMarkerRange`，先读回范围文字为“拼音”。光标收起和选中标记时都得到 `S湖eed`，均为普通 `insertText` 且组合终止数据为空。进程内原生对照则收到“湖”。只改用文字标记寻址不能补足提交事件。

## 系统布局、合成按键与后续输入

另取 `nativeIME65` 的 14 条前台试次，使用来宾现有的 ABC 布局。通过 [UCKeyTranslate](https://developer.apple.com/documentation/coreservices/1390584-uckeytranslate) 核对布局，用合成键位事件按 Option-E 建立[系统死键](https://support.apple.com/guide/mac-help/enter-characters-with-accent-marks-on-mac-mh27474/mac)。输入框随即为 `S´eed`，标记起点 1、长度 1，光标在 2。独立记录本次操作和后续一次 E。构造键位的对照仅用于隔离来宾，定向 SDK 操作未改用全局输入。

| 试次 | 本次结果 | 再按一次 E |
| --- | --- | --- |
| 系统 E 与定向 `App.press_key("e")` | 都得到 `Séeed`，都收到 `insertFromComposition` 与包含“é”的组合终止事件 | 各追加一个普通 e |
| 显式 Unicode 按键“é” | 收到按键，未输入，标记仍在 | 此时才提交 é |
| 定向窗口与元素 `type_text("é")` | 都得到 `Séeed`，均触发普通 `insertText`，组合终止数据为空 | 各追加一个普通 e |
| 进程内 `insertText("湖")` | 得到 `S湖eed`，组合终止数据含“湖” | 实际输入了 é，表明布局仍保留先前的重音 |

`nativeIMETrace65` 另做 14 条对照，仅在夹具的 WebView 内记录接收方方法。系统 E 与定向 E 在真实死键上都进入输入客户端的 `insertText`。对人工建立的同一重音字符，定向 E 未触发插入。两次的当前选区不同。单凭标记文本推算下一键会有漏写风险。对人工建立的“拼音”，`nativeIME65` 中的系统 E、显式 Unicode “湖”和定向 E 都只产生按键事件。当前保留调用者显式按键的语义，未把普通文本插入自动改为键位输入。

`nativeIME65Cover` 对系统死键和人工“拼音”各做一次仅切换前台、一次窗口输入和一次元素输入。切至独立前台进程后，系统死键 3/3 在 SDK 编辑之前已经取消，人工标记 3/3 仍在。4 次 SDK 操作的正文均正确，独立前台进程、遮挡、指针和剪贴板均保持。4 张回执都记录了进程内激活通知，WebView 的应用活动状态、键窗口和页面焦点随之改变。两条无操作对照没有这些内部变化。系统前台保持与目标内部状态保持须分别报告。

## 真实简体拼音与下一键

在 macOS 15.2 来宾中，n44 的 `nativeIME66Active`、`nativeIME66Extra` 和 `nativeIME66Cover` 用系统简体拼音输入 `ni hao`，并从 WebView 和页面两端确认标记已经形成。随后分别请求写入候选词“你好”和不同的文字“湖”。每次再按 M 检查输入法还保留了什么。下列分母只包含已建立真实拼音标记的试验。

| 入口 | 当次效果 | 下一键 |
|---|---|---|
| 实际空格和 SDK 定向空格，各一次 | 两次都提交“你好”，组合结束数据也是“你好” | 新标记为 `m` |
| 直接调用夹具内部的 `insertText`，两次 | 都收到提交回调且正文正确 | 两次都复现了旧拼音，标记成为 `ni hao m` |
| SDK 的窗口和元素 `type_text`，两个目标文字分别在前台和遮挡下执行 | 8/8 正文正确并清除了标记。8 次均收到普通 `insertText`，组合结束数据为空，回执只报告已派发 | 8/8 只出现新标记 `m` |

遮挡组的独立前台进程保持前台，目标应用内部仍发生了活动变化。各组退出后都分别核对已恢复原 ABC 输入源。另用 `nativeIME66Accent` 对照真实死键与人工同形标记，两者的选区也匹配时，定向 E 仍只在真实死键上输入 é。由此要分开检查正文、组合提交回调和下一键，不能从相同的标记字符和光标位置推导输入法候选或替用户提交空格。

## 复查方法

在隔离的 macOS 桌面准备好驱动和无障碍权限，再运行[手动探针](../../tests/manual/macos_webkit_edits.py)。两个命令使用独立的输出目录。

```sh
(cd os_adapter/macos && swift test -j 2 --filter 'NativeWebKitRangeInsertionTests|NativeWebKitProviderTests')
uv run --extra agent python tests/manual/macos_webkit_edits.py evidence/web-marked --marked
uv run --extra agent python tests/manual/macos_webkit_edits.py evidence/web-marked-strict --marked-commit
```

`--marked` 核对实际目标、最终值、保存、前台和回执，含邻框预编辑、已确认、已取消三类相邻情形。邻框正文保留时，其组合仍可能被 WebKit 结束。`--marked-commit` 另要求目标组合回调含提交文本。按 n44 的回调记录，严格检查应报告 4 个差异。两种运行都保留 `result.json` 供复核。
