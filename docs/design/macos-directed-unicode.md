# macOS 定向文字输入的松键与自动跳格

网页在收到第一个完整字符后把焦点从 Destination 移到 Reference。两格内容都可以正确，Reference 却收到一枚用户未输入的字母键，触发只绑定在这一格的预览。[阶段记录](next-stage-results.md) 中单个 UTF-16 单元的定向输入已有修复。此处单独检查多个 UTF-16 单元、原始字节与弹起按键在下一格的实际效果。输入法的[活动预编辑](macos-webkit-composition.md)属于另一条机制。

## 为什么要看接收方

[Quartz 的键盘文字文档](https://developer.apple.com/documentation/coregraphics/cgevent/keyboardsetunicodestring%28stringlength%3Aunicodestring%3A%29)说明应用框架可自行解释虚拟键。一次 `CGEvent.postToPid` 已返回、按下和释放都能读回完整 Unicode，仍须检查接收方的 [NSEvent.characters](https://developer.apple.com/documentation/appkit/nsevent/characters)。[WebKit 的键名转换](https://github.com/WebKit/WebKit/blob/WebKit-7620.1.16.11.8/Source/WebCore/platform/mac/PlatformEventFactoryMac.mm#L218-L265)将字符和物理键码分开处理。对应的[按下与释放入口](https://github.com/WebKit/WebKit/blob/WebKit-7620.1.16.11.8/Source/WebKit/UIProcess/mac/WebViewImpl.mm#L5567-L5605)分别调用[输入上下文](https://github.com/WebKit/WebKit/blob/WebKit-7620.1.16.11.8/Source/WebKit/UIProcess/mac/WebViewImpl.mm#L4960-L4985)，在解释完成时继续投递。源码解释了观察层次，不能证明来宾内部某次事件倒序的具体原因。

[UI Events 的键字符串规则](https://www.w3.org/TR/uievents-key/#key-string)使用 NFC。网页脚本也可以逐码元比较。这两种检查必须同时保留。输入 `e\u0301` 时，实际正文、按下和每次编辑的 UTF-8 都应为 `65 cc 81`。该字母的预组形式 `é` 是 `c3 a9`。规范等价不能授权改写请求、拟插入文字或已保存值。

## 怎样复查

两个宿主分别为独立 WKWebView 和 Safari。在前台窗口覆盖目标并持续键入时，分别用原窗口应用和绑定元素执行一次定向输入。页面监视受信任的 `keydown`、`beforeinput`、`input`、`keyup`。测试跳格、带前缀的跳格、在中间字符取消按下，以及在中间字符取消插入。取消后预期只留下 `xz`。只有真正输入 a 或 e 时，跳格后的 a/e 预览才应执行。另一个监听器记录预组字符和分解字符的精确命中。

每次按页面事件序号核实接收字段和顺序，同时核实驱动原生事件、物理码、前台按键、覆盖顺序、鼠标及剪贴板。单独记录文字原样、松键原样以及只允许松键使用单单元 NFC 的结果。不能拿三项中较好的一项代替整条链。

- n44 基线每端 9 次。均正确写入或否决，并有 14 对完整原生按键。两端各 6 次逻辑松键与实输字符不同，每端 2 次应有预览之外又误触 a 三次、e 一次。原生键码为 KeyA 的汉字却能正确报告逻辑文字。按物理位置绑定的快捷键仍需独立检验。
- n44kc 对满足组合符条件并可合成一个 UTF-16 单元的字符，只在定向松键的 AppKit 构造里使用预组键名。与 n44 的 36 对操作全部保留原始按下、编辑、最终值、否决与物理码。18 个适用样本的松键均为 NFC，错误的 a/e 预览从 8 次降为零，另有 4 次命中新字形的监听器。实际网页却有 9 次先松后按，6 次释放仍到原框。这个方案不能单独采用。
- 第二组只在 n44kb 和 n44kg 间交错，每版 14 次。n44kb 用 AppKit 同时构造两个事件，按下仍带原文，松键使用预组键名。n44kg 保留原始按下构造，仅在需要这类松键时把提供者往返补足到已有的 10 毫秒按下时间。

| 只比较第二组每版的 10 个可组合样本 | 同源构造 n44kb | 补足保持时间 n44kg |
| --- | ---: | ---: |
| 原始字段、按下、输入、否决及前台正确 | 10/10 | 10/10 |
| 松键逐码元与请求一致 | 0/10 | 0/10 |
| 松键是 NFC 键名 | 10/10 | 10/10 |
| 页面顺序正确 | 4/10 | 10/10 |
| 松键送到预期字段 | 5/10 | 10/10 |
| a/e 误预览 | 0 | 0 |
| 6 个跳格例中命中预组键名监听器 | 1 | 6 |
| 原生一对事件返回时间差的中位数 | 0.187 毫秒 | 11.957 毫秒 |

n44kg 的 6 次跳格都新增预组字符的精确匹配。例如 `key === "é"` 将在输入分解重音后成立，`key === "e\u0301"` 仍未成立。测试只记录这个监听器执行，没有另外提交表单。两版的两个真正 e 阳性对照均触发预期预览，两个表情仍都误触 a。独立 AppKit 宿主另做 n44 和 n44kc 各 8 次，应用与元素两种范围都保留了 NFD 正文及两个 Quartz 原始载荷，松键从 e 变为 é，表情问题仍在。这里没有验证 n44kg 在该原生宿主上的实际投递。

## 为什么不把原文直接写进松键

内存原型同时把原始多单元文字传给 `NSEvent.keyEvent` 的 `characters` 与 `charactersIgnoringModifiers`。最初的 AppKit 对象能读回原文。对表情、分解重音、旗帜、变体等 9 组样本，转为 Quartz 时，18 个按下和松键的序列化结果均与两个字段都为空时相同。再以 `keyboardSetUnicodeString` 补回原始文字，Quartz 18/18 完整，重建的 AppKit 按下 9/9 完整，松键 0/9。将原文、空串、预组形式在两个字段间交叉组合也不能同时保留分解重音的原始按下和原始松键。若给按下也指定预组键名，虽然 Quartz 文字仍是原文，AppKit 按下已改变，原网页可能失去按下否决机会。

这批内存探针在 macOS 26.6.1 运行。它们只界定所试构造的回读行为。来宾中的网页与 AppKit 试验才说明真实接收效果。不得通过修改业务文字、替换成其他物理键、吞掉释放、拆分字符、忽略页面否决、改用全局输入或增加公共拒绝条件来掩盖问题。

## 保留的验收边界

上述多单元候选均未满足原始逻辑键名和无新增快捷操作的要求。继续分别检查原始正文、受信任按下、页面否决、跳格与释放顺序、逻辑及物理键、快捷操作和前台干扰。只有松键的 NFC 比较通过，不能据此承诺原任务已正确完成。

阶段证据库的 `replays` 中，`witnessPairs{WK,Safari}56` 是基线，带 `nfc56`、`more56` 后缀的是第一组交错对照，`bg56` 是第二组，`witnessMixedNativeRelease56` 是独立原生宿主。驱动 SHA-256 前 12 位依次为 n44 `c3ffb6af0d62`、n44kc `b8879ffeeef4`、n44kb `650022d70b2f`、n44kg `41fc5774e2ae`。每批的页面断言、合成字段十六进制和原生记录单独归档。
