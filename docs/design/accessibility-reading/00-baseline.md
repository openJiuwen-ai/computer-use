# P0　建立可信基线，定位信息第一次失真的环节

[总览与进度](README.md) · [合同](contracts.md) · 下一步 [P1 事实与几何](01-evidence.md)

**交付物**为可重复的样本清单、同输入的两版回放、逐阶段证据、人工标注及基准报告。先做一次当前构建对自身的对照，证明工具没有改变被测结果。此阶段不改变生产输出。

## 1　可复现起点

从干净的独立开发检出根目录执行。按[本机构建指南](../../build-from-source.md)准备 Rust、Python 与 uv。使用 Python 3.11–3.13 运行带参考客户端的回放。首次构建可能需要下载校验过的 Unicode 数据。编译扩展与构建平台驱动是两项独立工作。

```sh
uv sync --no-default-groups --group test --group build --extra agent
uv run --no-sync python -c "from pathlib import Path; from scripts.read_engine_build import build_read_engine, host_build; root = Path.cwd(); build_read_engine(root, root / 'computer_use_engine/interaction/read/accessibility' / host_build().filename)"
uv run --no-sync pytest tests/regression/accessibility/test_observation_facts.py tests/regression/test_migrated_read_provider_facts.py
```

实际系统验证时另执行 `uv run --no-sync computer-use-build`。记录 `git rev-parse HEAD`、本地差异、Python ABI、驱动版本和摘要、机器与系统、模型配置、实际加载的模块路径。使用 [observation_replay.py](../../../tests/manual/observation_replay.py) 报告中的 `engine` 核实工作器加载的扩展。不同检出各自构建，禁止拷贝另一版扩展充当本版。

### 生成一套不含用户数据的三帧样例

在仓库根目录运行 `uv run --no-sync python -` 并把下段作为标准输入，或在独立的实验目录中保存脚本并从仓库根运行。样例使用[原生帧构造器](../../../tests/regression/test_migrated_read_provider_facts.py)和[节点构造器](../../../tests/regression/test_migrated_read_projection.py)。输出目录仅用于本地实验。重复执行会更新同名样本。

```python
import json
import sys
from pathlib import Path
sys.path.insert(0, "tests")
from regression.test_migrated_read_projection import macos_node
from regression.test_migrated_read_provider_facts import observation, value

out = Path("outputs/read-proof")
out.mkdir(parents=True, exist_ok=True)
for i, status in enumerate(["待保存", "待保存", "已保存"]):
    frame = observation("macos")
    frame["read"]["intervalNs"] = [1000 + 10 * i, 1005 + 10 * i]
    frame["read"]["details"][0] = ["observation_id", value("capture-" + str(i))]
    frame["nodes"] = [
        macos_node("root", "AXWindow", "编辑", box=(0, 0, 400, 160), children=["status", "save"]),
        macos_node("status", "AXStaticText", status, box=(12, 32, 100, 24), children=[]),
        macos_node("save", "AXButton", "保存", box=(220, 26, 84, 36), children=[], action="AXPress"),
    ]
    (out / f"f{i}.json").write_text(json.dumps(frame, ensure_ascii=False), encoding="utf-8")
```

### 回放和核验

以下三个报告使用独占创建。重复运行时换一组新文件名或新实验目录，保留上一轮的证据。

```sh
uv run --no-sync python tests/manual/observation_replay.py --output outputs/read-proof/base.json outputs/read-proof/f0.json outputs/read-proof/f1.json outputs/read-proof/f2.json
uv run --no-sync python tests/manual/observation_replay.py --facts --output outputs/read-proof/trace.json outputs/read-proof/f0.json outputs/read-proof/f1.json outputs/read-proof/f2.json
uv run --no-sync python tests/manual/observation_replay.py --timings --output outputs/read-proof/time.json outputs/read-proof/f0.json outputs/read-proof/f1.json outputs/read-proof/f2.json
```

```python
import json
from pathlib import Path

def report(name):
    return json.loads(Path("outputs/read-proof", name + ".json").read_text(encoding="utf-8"))

a, b, c = map(report, ("base", "trace", "time"))
assert len(a) == len(b) == len(c) == 3
for original, traced, timed in zip(a, b, c, strict=True):
    assert "facts" in traced and "timings_ns" in timed
    assert original == {k: v for k, v in traced.items() if k != "facts"}
    assert original == {k: v for k, v in timed.items() if k != "timings_ns"}
    assert set(original["refs"].values()) == {"root", "status", "save"}
assert a[0]["refs"] == a[1]["refs"] == a[2]["refs"]
assert a[0]["full"] == a[1]["full"] and "待保存" in a[0]["full"]
assert "已保存" in a[2]["full"] and "已保存" in a[2]["client"]
print(a[0]["refs"], b[0]["facts"]["unavailable"])
```

检查首帧能选中 `save`，第二帧不凭空产生变化，第三帧更新属于 `status`。动作目录未完整给出时，保留未知。该合成序列没有执行保存，不能用它证明点击效果。若不同运行的报告不一致，先定位变化字段，核实时间性元数据、扩展与能力，再判断是否允许差异。

当前脚本按一个平台、会话和窗口顺序处理一组帧。每组单独启动。实采请逐项重复 `--capability 名称` 传入采集时握手能力。未提供时使用空集合，例如上述最小样例。能力不明时标模拟，不能当真实驱动供给。gzip 可用，两个版本必须用同一份文件，摘要包含原文件字节。

## 2　历史事实与待验证问题

前期在当时工作区的公开紧凑路径回放了 31 组实采首帧，正文及编号与对应归档一致。有些应用重复出现。以下用于选取风险样本，不能替代当前构建的基线。

| 平台 | 首帧 | 关联元素 | 已观察 | 主布局前失去独立位置 | 布局独立主元素 | 布局后再合并 |
|---|---:|---:|---:|---:|---:|---:|
| macOS | 17 | 3794 | 3777 | 354 | 3423 | 47 |
| Windows | 10 | 778 | 731 | 48 | 683 | 0 |
| Linux | 4 | 1024 | 850 | 0 | 850 | 0 |

- 原始声明 5745 项。Windows 的 149 个 `text_range` 为辅助对象。5596 个元素引用中 238 个属性为空指针，实际观察到 5358 个元素。
- 402 个提前退出独立布局的元素含 366 个折叠和 36 个展开。287 个在 Projection 首次局部空间保护之前经 `associate_labels` 合并，另 115 个在后续局部规则中变化。402 个均有正面积，373 个与唯一目标矩形不同，23 个相同，6 个无唯一目标。原始证据仍可能被专门规则取回。
- `select_row_representatives` 发生在主布局之后。不得计入前置损失。前置计数也不能解释成已有 402 个功能缺陷。
- UIA 计算器 129 个已观察元素均进入布局，43 个内联标签中过去观察到 23 个纯私用区内容。离线替换在该帧中从 1926 降至 1535 或 1263 个 `o200k_base` token。后者同时把其余文字自然并入按钮，属于可测假设。
- 原始归档没有随本手册分发。可用下文的合成正反例建立新样本。取得旧归档后按摘要、能力和组别重新核对，不能用合成帧冒充原始题组。

## 3　按真实归属对账

在 [observation_facts.py](../../../tests/manual/observation_facts.py) 和 [FFI 诊断](../../../computer_use_engine/interaction/read/accessibility/src/ffi/delivery/evidence.rs) 的已有输出上逐步扩展。先查现有字段，无法从当前报告证明的结论留空。只在显式追踪时收集额外证据。

| 要回答的问题 | 现有入口 | P0 需要补齐或验证 |
|---|---|---|
| 原始对象是否取得 | `input`、`facts.nodes`、`targets.unobserved`、`outside_window` | 区分对象、辅助值、未读、未展开、外部关系和范围 |
| 字段是否被改写 | 原生属性顺序、规范化路径、`disposition`、`facts.unavailable` | 重复键按出现位置追踪，区分原始路径、归一化字段、渲染槽和缺证据 |
| 谁失去独立位置 | 各根 `facts.projection` 的 `stages`、`elisions`、`fields`、`layout` | 在各根记保留、折叠、提升、恢复和未参与原因，能回溯到最初来源 |
| 为何分为一组 | 现有布局块、成员、父级及字段来源 | 记录候选证据、冲突、决胜理由、回退区域，按需采样冲突对 |
| 展示后谁还能操作 | `refs`、`targets.prepared`、正文、共享声明、详情 | 原始接收者、命令、作用域与实际正文片段分开。详情地址不能证明可见 |
| 模型收到什么 | `full`、`blocks`、`observed`、`client`、`retained` | 对照预算、基线、合并和裁剪，定位最后一个正确的层次 |

对旧回放按帧和根取集合。将公开引用还原为原始对象，分别计算已观察、提前折叠、主布局 primary、布局成员、后置折叠、详情和实收。旧样本的“已观察 = 布局独立主元素 + 前置退出”只适用于这批样本。引入布局专用成员后允许集合相交，改查每个来源是否有合理去向。不能把 `changes` 次数直接相加当节点数。

新增追踪建议仅输出来源 ID、规则、阶段、证据类型、前后归属、可恢复去向和覆盖范围。每个冲突保留本地可复现的最小输入。生产日志不加入原始正文、受保护内容或额外截图。测试数据先脱敏，保持几何、重名、重复、字段长度类别和关系结构。摘要也按受控数据保管。

### 先冻结五个运行阶段的成本

P0 横跨全部阶段，读取运行时不额外执行一次 P0。先按[工程效率实施指南第 5 节](efficiency.md)建立计数，再把每项计数与一个可改变其值的合成样例配对。对现有实现单独测量预览、正式准备、渲染和详情，在同一捕获内合计全量工作。具体做法如下。

1. **设定分母。** 每组记录已观察元素、关系目标、文本字节、布局参与来源、应展示的独立目标和必要字段。不要把未读引用或辅助范围当成被省掉的完整 Atom。
2. **用原版验证计数。** 在实际构造函数入口和输出消费点分别计数。保留原版提前构造、重复压缩和后置弃用的真实次数。旧版没有独立的 Stage 4 计划时，选中集合按人工标注或最终去向核验，不能填一个猜测数字。
3. **隔离干扰。** 同一构建开关追踪各跑一次，先确认正文、引用、错误和历史一致。单独关闭计数跑正式计时。现有回放会读取完整正文，另在按需测试中只请求增量、只请求详情、只预览不渲染，防止测试器自己触发额外工作。
4. **冻结性能判断。** 按平台和场景保存基线对自身的重复波动、实际运行次数、可接受的 CPU、峰值内存、p95、p99 范围和理由。结构计数与机器耗时分别验证，按[验收手册](validation.md)归档。

## 4　最小样本库与标注

用仓库的 `macos_node`、[uia_node](../../../tests/regression/accessibility/test_compound_caption_delivery.py)、[三平台 observation](../../../tests/regression/test_migrated_read_provider_facts.py) 等生成等价帧。平台字段按原协议编码。对每类至少准备正例、相邻反例、缺一项证据、一次变化和反向撤回。为几何、关联、动作、状态分别做单变量扰动，不把多个变化归到同一原因。

| 组 | 最小构造 | 最值得验证的变化 |
|---|---|---|
| A 双列开关 | 两行文字和两个开关，显式双向标签关系，左右完全分离 | 移动一个标签、撤回关联、交换归属、改为多目标 |
| B 计算器 | 有名称按钮内一个被动 Text，值分别取私用区、`DEG`、`log`、`7` | 加独立动作、父名为空、`DEG → RAD`、移出按钮 |
| C 同框父子 | 容器和按钮同框，只有子有默认动作 | 父有独立菜单、两者同名但接收者不同 |
| D 区域与重复行 | 两张同名卡片，各有标题、图标、按钮 | 去掉边界、换列顺序、其中一张改为多行 |
| E 零宽与文本 | 零宽字符、独立选区、普通文本中的不可见字符 | 宽度为零、缺失和正值，切换编辑焦点 |
| F 集合与续页 | 主页仅暴露部分表格，存在外部引用和下一页 | 重排、跨页同名、过期游标、局部读取 |
| G 交付 | 两个同名对象分别持有不同状态和命令 | 只交换来源，文字含编号、竖线、换行，预算恰好裁掉声明 |
| H 移动端 | 合并语义按钮、滚动卡片、独立尾部动作、输入法层 | 旋转、放大、虚拟列表复用、读屏焦点与输入焦点分离 |

每个样本登记 `case_id`、来源类别、会话范围、帧摘要、原生对象身份、手工预期、禁止出现的归属、必要状态、允许的等价表达、下一步、原应用效果见证及不可测项。标注在看候选结果前冻结。将开发集、已知回归集、未见应用集分开。

## 5　完成条件

- [ ] P0.1 固定源码、差异、实际驱动与扩展摘要、帧顺序、握手和权限。证据 [实验记录](experiments.md)。驱动、握手和原机授权仍需复核。
- [x] P0.2 三帧自对照通过，开启追踪、计时均不改变编号和交付。证据 [实验记录](experiments.md)
- [x] P0.3 在 A–H 建立最小样本和标注，登记实际覆盖及缺口。证据 [A–H 开发集](examples.md)，不计入盲测。
- [x] P0.4 对一次折叠、一次零宽、一次未读、一次历史裁剪形成端到端来源链。证据 [三帧来源链及预算对照](../../../tests/regression/accessibility/test_retained_delivery.py)
- [ ] P0.5 按[验收手册](validation.md)冻结性能与模型对照口径。证据 已固定离线计量口径，模型题面和发布容差待锁定。
- [x] P0.6 已登记 E1–E8 输入、预期目标和计数来源，确认重复工作能被观察到，区分未测项与实测零值。[实验记录](experiments.md)

未取得某平台实采时，可以继续公共算法开发。该平台的实际效果保持未验证。诊断如果改变生产结果，先修诊断再比较。
