# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Translate a single, foreground, human input to XCTest. Never retry input."""

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError

from .elements import ELEMENT
from .touch import Touch


def unsupported(intent):
    return local_failure(f"iOS does not support {intent}", "unsupported_operation", "iOS")


class Input:
    def __init__(self, foreground, images, elements):
        self.device = foreground.device
        self.touch = Touch(foreground, images, elements)
        self._receiver_checked = False

    async def _require_receiver_support(self, node):
        if self._receiver_checked:
            return
        try:
            version = await self.device.request(f"element/{node}/attribute/cuaInputVersion")
        except ComputerUseError as error:
            if error.code not in ("invalid_request", "unsupported_operation"):
                raise
            version = None
        if version != "1":
            raise local_failure(
                "WebDriverAgent lacks the iOS input receiver checks. Use the SDK's WDA build.",
                "input_unavailable",
                node,
            )
        self._receiver_checked = True

    async def dispatch(self, screen, kind, args, node=None, points=()):
        if kind == "home":
            return await self.device.mobile("pressButton", name="home", write=True)
        if kind == "swipe" and not screen.timed_touch:
            return await self.device.mobile("swipe", direction=args["direction"], write=True)
        if kind == "click":
            if args.get("button", "left") != "left":
                raise unsupported("mouse buttons")
            double = args.get("count", 1) == 2
            if node:
                await self._require_receiver_support(node)
            if node and not double:
                return await self.device.request(f"element/{node}/click", {}, write=True)
            target = {"elementId": node} if node else {"x": points[0][0], "y": points[0][1]}
            return await self.device.mobile("doubleTap" if double else "tap", **target, write=True)
        if kind in ("insert", "replace", "key"):
            return await self._type(screen, kind, args, node)
        if kind in ("drag", "scroll", "gesture", "swipe"):
            return await self.touch.perform(screen, kind, args, node, points)
        raise unsupported(kind)

    async def _type(self, screen, kind, args, node):
        if kind == "key":
            key = args["key"]
            text = {"Return": "\n", "Tab": "\t", "space": " ", "BackSpace": "\b"}.get(key, key)
            if len(text) != 1:
                raise unsupported(key)
        else:
            text = args["text"]
        if node:
            await self._require_receiver_support(node)
        elif screen.focus and kind != "replace":
            # Only unbound input names the current keyboard recipient. The
            # runner checks its foreground process again at dispatch.
            node = screen.focus
        else:
            node = (await self.device.request("element/active"))[ELEMENT]
        if kind == "replace":
            await self.device.request(f"element/{node}/clear", {}, write=True)
            if not text:
                return
        try:
            await self.device.request(f"element/{node}/value", {"text": text}, write=True)
        except ComputerUseError as error:
            if kind == "replace":
                raise ComputerUseError(
                    {
                        "code": error.code,
                        "effect": "partial",
                        "target": node,
                        "detail": f"Clear dispatched. {error.detail}",
                    }
                ) from error
            raise
