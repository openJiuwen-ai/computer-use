"""Decision-frame evidence only. No new capture or hit testing."""

from math import ceil, isfinite

GUIDANCE = "窗口标题和矩形是定位线索，结合当前焦点和内容确认编辑对象。"


def bounds(view):
    """Integer clicks mapping inside the reported AX box, inclusive on both ends."""
    box = getattr(view, "window_bounds", None)
    pic = view.image
    if not box or len(box) < 4 or not pic:
        return None
    if not pic.frame or pic.anchor is not None or not pic.source:
        return None
    geometry = pic.frame
    low, high = [], []
    for i in range(2):
        start, extent = box[i], box[i + 2]
        origin, scale = geometry.origin[i], geometry.scale[i]
        size, source = (pic.width, pic.height)[i], pic.source[i]
        if not all(map(isfinite, (start, extent, origin, scale, size, source))):
            return None
        if min(extent, scale, size, source) <= 0:
            return None
        # Inverse of Screenshot.point followed by Frame.screen_point. A rounded
        # down left edge could send a click just outside a fractional boundary.
        a = (start - origin) * scale * size / source
        b = (start + extent - origin) * scale * size / source
        if not 0 <= a < b <= size or ceil(a) >= ceil(b):
            return None
        low.append(ceil(a))
        high.append(ceil(b) - 1)
    return low + high


def scroll_step(view, command):
    """Choose a default wheel distance without re-reading or retargeting the input."""
    if "pages" in command:
        return command
    box = bounds(view)
    ref = command.get("ref")
    if box and isinstance(ref, dict) and "pixel" in ref:
        x, y = ref["pixel"]
        if not (box[0] <= x <= box[2] and box[1] <= y <= box[3]):
            box = None
    # Desktop wheel pages use the display. An observed window is an upper
    # bound on its scrollable content, not necessarily the actual scroller.
    axis = 1 if command["direction"] in ("up", "down") else 0
    pages = 0.35 * (box[axis + 2] - box[axis] + 1) / (view.image.width, view.image.height)[axis] if box else 0.2
    return dict(command, pages=pages)


def evidence(current, previous, receipts):
    """Separate the prior dispatch geometry from what the current AX read shows."""
    hints = {}
    ui = current.view.state()
    box = bounds(current.view)
    if box:
        hints["当前AX窗口像素范围[左,上,右,下]"] = box
    focused = ui.get("文本位置", {}).get("编号")
    if focused is not None:
        hints["当前文本焦点编号"] = focused
    if not previous:
        return hints
    old = previous.view.state()
    if old.get("app") and ui.get("app") and any(old.get(k) != ui.get(k) for k in ("app", "title")):
        hints["应用或标题变化前"] = [old["app"], old.get("title", "")]
    box = bounds(previous.view)
    if box:
        x1, y1, x2, y2 = box
        outside = []
        for r in receipts:
            if r.get("frame") != previous.seq or r.get("status") not in ("dispatched", "verified"):
                continue
            cmd = r.get("command", {})
            ref = cmd.get("ref")
            if cmd.get("op") in ("click", "double", "right_click") and isinstance(ref, dict) and "pixel" in ref:
                x, y = ref["pixel"]
                if not (x1 <= x <= x2 and y1 <= y <= y2):
                    outside.append([x, y])
        if outside:
            hints["上批已派发到当时AX窗口矩形外的点击坐标"] = outside
    return hints
