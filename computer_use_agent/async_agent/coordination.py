"""Public facts are immutable once released. The latest complete note survives a new draft."""

WORK = """你是电脑助手的后台分析者，只为另一位操作者交接工作。此处不直接给用户答复，也不发操作命令。根据已获得的全部资料，尽量把现在能完成的计算和判断都完成。交接一份紧凑、可独立使用且便于逐项更新的工作记录，按任务所需顺序保留具体对象、对应关系、计算后的值、已确定的正文和缺少的依据，仅保留适用的内容。说明结论依赖的数据，不要猜测或替代实际观察。不用控件编号，不陈述思考过程。直接输出记录。"""

V2_EXECUTE = """已有工作记录只代表其所见时点，partial 只含已经发布的部分，不能据此认定覆盖完整。按照时间顺序核对当前观察。具体操作目标已知时直接发命令。只在需要更新事实或完成判断时，先写一行 fact 加精简的最新事实和必要中间值，随后只发命令。多种操作都能满足要求时可自行选择。仍须从多项原始资料得出尚无依据的决定时，写 help 加未决问题，交给正在并行工作的 Main。"""


HYBRID = """只在需要用当前观察更新已有事实或完成判断时，先写一行 fact 加精简的最新事实和必要中间值。能直接定位已知目标时跳过这一行。随后只发命令。"""

EXECUTE = (
    "已有工作记录只代表其所见时点，partial 只含已经发布的部分，不能据此认定覆盖完整。"
    "历史 fact 是操作者当时的判断，不是操作回执。依据最新观察核对并修正。"
    + HYBRID
    + "多种操作都能满足要求时可自行选择。仍须从多项原始资料得出尚无依据的决定时，写 help 加未决问题，交给正在并行工作的 Main。"
)


class Publication:
    """Record only line-complete public text. A failed stream never seals its tail."""

    def __init__(self, journal, decision, cid):
        self.journal = journal
        self.origin = {"call": cid, "through": decision.cut, "frame": decision.frame.seq}
        self.tail = ""
        self.index = 0

    def write(self, line):
        if line.strip():
            self.journal.add("state", "segment", **self.origin, index=self.index, text=line)
            self.index += 1

    def publish(self, _, chunk):
        self.tail += chunk
        before = self.index
        while "\n" in self.tail:
            line, self.tail = self.tail.split("\n", 1)
            self.write(line)
        return self.index > before

    def finish(self):
        self.write(self.tail)
        self.tail = ""
        self.journal.add("state", "sealed", **self.origin, lines=self.index)


def work_notes(events, stage, turn):
    """A partial update cannot silently replace the last complete result."""
    seen = set()
    drafts = {}
    done = None
    active = None
    for e in reversed(events):
        if e.turn != turn or e.seq < stage:
            break
        if e.kind == "user":
            # No automatic carry-over of an outdated commission.
            stage = max(stage, e.seq)
            break
        if e.actor != "state" or e.kind not in {"segment", "sealed", "error"}:
            continue
        v = e.value
        call = v["call"]
        if e.kind == "error":
            seen.add(call)
        if call in seen:
            continue
        if e.kind == "sealed":
            if done is not None:
                break
            done = call
        elif done is None and active is None:
            active = call
        if e.kind == "segment":
            drafts.setdefault(call, []).append(v)

    def project(cid):
        parts = list(reversed(drafts.get(cid, [])))
        if not parts or parts[0]["through"] < stage:
            return None
        return {
            "through": parts[0]["through"],
            "frame": parts[0]["frame"],
            "text": "\n".join(p["text"] for p in parts),
        }

    return {k: val for k, cid in (("complete", done), ("partial", active)) if (val := project(cid))}
