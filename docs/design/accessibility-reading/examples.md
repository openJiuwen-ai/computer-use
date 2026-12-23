# A–H 最小开发样本与验收标注

[手册](README.md) · [基线口径](00-baseline.md) · [测量结果](experiments.md)

本批为 2026-12-18 固定的开发回归集。13 份仓库内合成帧分别使用一个新捕获，源会话名为 `session`，按 `window` 范围读取。相同会话名不能跨样本复用身份。每项均已在隔离 release 构建回放。测试中有显式多帧的组沿用各自的会话顺序。以下登记的是已知机制和预期，不能作为未见应用或独立盲测的成绩。

## 1　如何判定一次观察够用

评判时用公开编号反查源对象。可接受行内、副标题、原生层次或视觉分组等不同写法，条件是每项关键信息仍能归回原对象，且下一步指向唯一可解释的目标。只有详情能找到独立命令、正文中却完全没有可发现入口，应按信息缺口复核。计量时把正文、补读与历史占用分开。

| 编号与来源 | 必须能得到的信息和下一步 | 必须排除的误读 | 真机需另取的效果见证 |
|---|---|---|---|
| A、A2　AX 权限 | `label` 的 Terminal 关联 `switch`。两个开关均开。要打开 Terminal 菜单应找 `switch` 的 `AXShowMenu` | 移动标签、负屏坐标不能把标题交给更近的 `two`，后者只报告 `AXPress` | 菜单对应原开关，另一开关不改变 |
| B、B2　UIA 按钮 | `button` 分别为 Angle 与 Add。前者需同时读到 `DEG`，执行入口为父按钮的 `Invoke.Invoke` | 不把 `label` 的文字解释为另一个主操作。后者的私用区字符不应独占一行 | 切换后读到真实单位。加号绑定和运算结果正确 |
| C　AX 同框 | Item 1 由 `b-1` 接收 `AXPress`，菜单由 `g-1-0` 接收 `AXShowMenu` | 不能因同框删掉任一入口，不能把菜单交给 `g-1-1` | 按下和展开菜单各发生一次，受体各自正确 |
| C2　AT-SPI 同名 | `owner` 和 `target` 都是 Save 且各自报告 `click`。按要求选按钮或文字 | 不能用相同名称或标签角色撤掉文字的命令 | 分别观察两个接收者，确认各自实际效果 |
| D　AX 双区记录 | 右侧 Slot 02 的 `right-1-state` 为 Sent。对应入口为 `right-1-open`，右侧第一条禁用 | 不迁移到左侧、禁用项或其他行。窗口外条目不能宣称屏幕可见 | 查明滚动容器和实际打开的条目 |
| E　UIA 零宽和未读 | `cursor` 的宽度为零且有 `Invoke.Invoke`，`button` 显示 RAD。`external` 在本次范围外 | 零宽不等于无动作。未观察不等于删除。不能将外部引用说成已准备的目标 | 单独验证调用接收者和扩展范围后的引用身份 |
| F　AX 部分表格 | Inventory 捕获 80 行中的 20 行。第 4 行第 2 列 `c3-1` 为 Backorder，只有 `AXPress`，后续应按已暴露范围继续查询 | 不能把其他格的 `AXShowMenu` 赋给例外格，不能用当前页代替全部行 | 下一页内容、游标有效性及行列身份须由真实端确认 |
| F2　AX 展开表格 | 第一列为 Asset，`heading` 自身能按，`cell-3-31` 是末行第 32 列 | 不能按生成编号处理真实列名，或让表头替代单元格 | 列头排序和单元格操作需落到不同对象 |
| G　AX 同名命令 | Inbox 的 `first-toggle` 为开，Nearby 的 `second-toggle` 为关。打开 Nearby 要选 `second-button` | 两个 Share 和两个 Open 不得互换。外层菜单属于 `layer-3` | 在目标分区核对变化和另一分区的不变状态 |
| H　Android 快照 | Order A 卡片 `root` 报告 `ACTION_CLICK`，更多菜单 `more` 报告 Choose delivery 和 `custom-73` | 不能把自定义动作升级成对根对象的单击，也不能暗示离线可派发 | 在提供方受控测试中逐个记录实际接收者 |
| H2　iOS 快照 | 154 宽、270° 方向、上下折行。Night shift 对应 `first-switch` 的值 1，Music alerts 对应 `second-switch` 的值 0 | 不借邻行名称、焦点或能力。未提供命令不等于证实没有命令 | 旋转前后分开验证场景、窗口、值和可操作性 |

## 2　对应回归与缺口

- [A](../../../tests/regression/accessibility/test_source_layout.py)还检查标签换绑、多目标和跨区。[B](../../../tests/regression/accessibility/test_control_display_text.py)包含数字、运算名、独立命令、位置变化及单位撤回。[C2](../../../tests/regression/accessibility/test_independent_item_caption.py)处理同名父子的动作与标题变化。
- [D](../../../tests/regression/accessibility/test_visual_record_delivery.py)覆盖视口、局部更新和分组。[E](../../../tests/regression/accessibility/test_retained_delivery.py)走 DEG、RAD、RAD 三帧和 110 预算的参考客户端，另见[选区端点](../../../tests/regression/accessibility/test_text_selection_ranges.py)。[F](../../../tests/regression/accessibility/test_numbered_cell_ranges.py)覆盖跨行、部分记录和例外。[F2](../../../tests/regression/accessibility/test_collection_demand.py)对照有无表头及逐格展示。
- [G](../../../tests/regression/accessibility/test_layout_invariance.py)对照层级、缺框、缩放、菜单。[移动布局](../../../tests/regression/accessibility/test_mobile_layout.py)和[快照](../../../tests/regression/accessibility/test_mobile_snapshot.py)对照合并、并排、折行、焦点、键盘、模态及密码。
- 所有真机见证均待采。实际续页游标、移动列表复用和跨设备重连不在静态样本内。独立模型评测须在查看候选前另行抽取并冻结未见应用、标注、任务、评分规则和容差。未向外部服务提交这些帧。

## 3　复现输入摘要

从仓库根目录按 [P0](00-baseline.md) 准备扩展及 Python 环境，将 `tests` 加入 `PYTHONPATH` 后运行下列代码。摘要对 UTF-8、字典键排序、紧凑 JSON 计算，列表次序保留。这里规范化字节用于识别合成内容。MCP 回放另记实际收到的文件字节摘要。

```python
from hashlib import sha256
import json

from manual.observation_work import controls, table
from regression.accessibility.test_control_display_text import button_frame
from regression.accessibility.test_independent_item_caption import item
from regression.accessibility.test_layout_invariance import two_panes
from regression.accessibility.test_mobile_layout import settings
from regression.accessibility.test_mobile_snapshot import message
from regression.accessibility.test_numbered_cell_ranges import page
from regression.accessibility.test_retained_delivery import companion
from regression.accessibility.test_source_layout import switches
from regression.accessibility.test_visual_record_delivery import lanes

cases = {
    "A": switches(),
    "A2": switches(label_y=846, left=-640),
    "B": button_frame("DEG", name="Angle"),
    "B2": button_frame(),
    "C": controls(2, 2, menu=True),
    "C2": item("linux", "Save", label=True),
    "D": lanes(changed="right-1"),
    "E": companion("RAD"),
    "F": page(exception=True),
    "F2": table(32, header="Asset"),
    "G": two_panes(menu=True),
    "H": message("android"),
    "H2": settings("ios", "below", orientation=270, width=154),
}
for case_id, raw in cases.items():
    data = json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    print(case_id, sha256(data).hexdigest())
```

```text
A 6a278b079c026e39dd60765b3c3b98f8c53e615bcdfc375377e79b134a4defb4
A2 586d0483b90b99f231db383b2768ad5c4d16cc2c983066d894cfe8d6dfef1f6e
B 34c77addfa51275bac00cb83a3a0b6a5c2f296f2ae18a6c7aee8b1410f712d21
B2 2e4f39b56321c8967cc3dc24ed4cf28a1c8092d66448167f6126e872cbc0188f
C 4e4235001a6fa9e928f6c48dd3eb76d9bdea88664c44d5a676e3586de31e4234
C2 810e61f09762f45f28e50a44713f24e888fb5461809655c138709fa1b6b432d0
D 7a273e5761e16a4c92cccc3eab0b248c2ce65565e1ef9477f3b4fa283a7318b8
E c3741f84377f6b76100cc712c4d33d6ce3793a03dd05109bede5d482f1f4fa04
F 26aa2e06cd33c61cd3c9e27688bc95c92e0cd445febde039129dca80426323e7
F2 7ff7614e28b6a71aeb1231595e9846686f75a798e9d04e9485ff08abcc96a750
G 5938873c8ea403095abed11ea13c586520041901744ba883c37b58c06f40a314
H 06a1ba8dad360fdf73f6841fddf65713912083b299db298565ee4922106fd1dc
H2 bd779cfb8013a1a24f7d67fa233729b1a5fb60f384df49927b8a173fe84d4e67
```
