# 受控移动快照 v1

[总览](README.md) · [平台规划](platforms.md) · [回归和完整帧生成器](../../../tests/regression/accessibility/test_mobile_snapshot.py)

## 范围

[MobileSnapshotReader](../../../computer_use_engine/interaction/read/accessibility/mobile.py) 是宿主侧的同步快照读取入口，接受一份已经取得的 Android 或 iOS / iPadOS 测试观察。调用经过同一份原生解码、事实、几何、编号和紧凑渲染代码。它不建立设备连接、请求权限、采集屏幕、派发动作或颁发活对象。声明的授权模式描述采集来源，实际授权需要由采集方完成。

已按 [P0](00-baseline.md) 构建扩展后，在仓库根目录运行以下 Python 示例。`message` 仅负责生成测试数据，接入方直接传符合合同的字典。

```python
import sys

sys.path.insert(0, "tests")
from regression.accessibility.test_mobile_snapshot import message
from computer_use.interaction.read.accessibility.mobile import MobileSnapshotReader

reader = MobileSnapshotReader()
first = reader.read(message("android"))
second = reader.read(message("ios"))
for view in (first, second):
    assert "Order A" in view.text and "More" in view.text
    assert "Order A" in view.detail(view.refs[0])
    print(view.platform, view.observation_id, view.stop_reasons, view.text)
assert set(first.refs).isdisjoint(second.refs)
```

同一读取器内每次读取预留独立编号区间。列表在下一帧复用同一个虚拟 ID 不会把上一帧的详情改指新对象。详情只属于对应的快照，跨读取器的编号不可比较。`stop_reasons` 反映实际读到的限制。快照没有根时，正文说明缺口。历史续页、跨设备差分和向真实应用重新定位不在 v1 的范围内。

## 输入

沿用项目现有的 `kind=observation` 帧和类型化原生值。顶层包含 `platform`、`session`、`roots`、`nodes` 和 `read`。`read.intervalNs` 是采集起止时间。`read.details` 传 `observation_id`、`surface`、`mobile_snapshot`。最后一项是**类型化记录**。下表和示例展示解开类型后的内容，线上仍按帧构造器的 `provider_value` 形式传递。

```json
{
  "version": 1,
  "mode": "observationOnly",
  "authorization": "test",
  "device": "lab-device",
  "osVersion": "test-system",
  "display": "primary",
  "orientation": 0,
  "space": "window",
  "windowToScreen": [1, 0, 0, 1, 0, 80]
}
```

| 项目 | Android | iOS / iPadOS |
|---|---|---|
| `platform` | `android` | `ios` |
| `authorization` | `test` 或 `service` | `ownedAppTest`，另需非空 `scene` |
| 元素的 `source` / `nativeType` | `android.accessibility` / `AccessibilityNodeInfo` | `ios.xcui` / `XCUIElementSnapshot` |
| 位置 | `space=screen` 取 `boundsInScreen`，`space=window` 取 `boundsInWindow`，物理像素 | `space=screen` 取 `frame`，点 |
| 文字与状态 | `className`、`text`、`contentDescription`、`hintText`、范围、选择、状态说明、输入焦点和读屏焦点 | `elementType`、`label`、`value`、`identifier`、`placeholderValue`、选中、启用 |
| 关系 | `children`、`parent`、`labeledBy`、`labelFor`、`traversalBefore`、`traversalAfter` | `children` |

方向为整数 0、90、180、270。方向进入观察空间标识，不能在已经转换过的边界上重复旋转。可选 `windowToScreen` 只在 Android 窗口空间使用。六项依次为 `a,b,c,d,tx,ty`，映射为 `(a*x+c*y+tx, b*x+d*y+ty)`。支持可逆、保持坐标轴或交换两轴的矩阵。缺失或暂不支持的变换保留窗口内可比位置，不据此猜测屏幕点。矩阵类型、长度或数字不合法是帧错误。

每个对象使用 `kind=element` 和独立源 ID。属性采用 `[source, name]` 键。原生关系在帧中显式列出带类型的目标及完整性，不能单靠几何推断。已报告操作采用 `["toolkit", "actions"]`，保留报告名、描述、原始 ID 和参数证据。未知操作和不完整目录不生成输入承诺。iOS 的按钮角色也不能证明平台已枚举点击动作。

## 受保护内容

采集方应在离开设备前清理机密，包括标识符、日志、帧级问题和截图。设备名、场景名、对象 ID、原生类型、字段名和关系目标只传非敏感的结构标识。样例均使用虚构值。

[序列化前保护](../../../computer_use_engine/protocol/observation/adapters/mobile.py)检查同一对象的每一份正向密码声明和 `secureTextField`。命中后对该项保留经类型检查的必要结构，其他值标记为 `redacted`，移除原始字节、自由文字、参数、额外元数据和身份详情。调用者的输入不被修改。Python 和 [Rust 入帧](../../../computer_use_engine/interaction/read/accessibility/src/wire_value/mobile.rs)同时检查未清理的受保护行。此机制依赖提供方正确标记受保护控件，不能从任意自由文本猜出隐私性质，也无法追溯清除采集端已经记录的内容。

## 复核

[相同语义，不同树形](../../../tests/regression/accessibility/test_mobile_layout.py)将两项设置分别建成合并、并排、上下折行三版。宽度为 280、480、154，方向为 0、90、270 度。Android 的完整双向关系可以证明标题归属，两项 `ACTION_CLICK` 仍由真实开关报告。iOS 夹具没有原生标签边，保留独立文字、值 1 和 0 以及顺序。不能据此臆造命令。缺外框、缺边、标题有命令、位置超出原行或目录未知时，保留独立来源。

还检查同框双窗口的同名按钮、弹层、键盘和受保护输入框。快照间复用同一提供方 ID 不会让上一份快照的引用指向新内容。当前不跨请求推测虚拟列表项身份。快照内容能证明报告的字段和能力，不能证明真实点击结果或后台权限。

```sh
uv run --no-sync pytest tests/regression/accessibility/test_mobile_snapshot.py tests/regression/accessibility/test_mobile_layout.py
```

现有夹具验证协议双方一致、真实来源、独立按钮与菜单、焦点区分、局部缺框、方向变化、窗口变换、虚拟 ID 重用、敏感字段和有限观察。移动端的已测范围为宿主进程读取合成帧。真机与模拟器、实时采集和授权握手仍按[设备验收表](platforms.md)分别记录。
