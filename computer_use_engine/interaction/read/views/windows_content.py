# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Windows-specific window collection and visible-desktop image recovery."""

from computer_use.interaction.read.acquisition.components.support import collect_component
from computer_use.interaction.records import instance_state

from .preparation import PreparedWindowSource


async def visible_desktop_image(controller, directory, ui):
    """Return Windows desktop pixels and their own map when exact window pixels are unavailable."""
    if getattr(ui, "_strict_window", False):
        return None, None
    controller.port.capture_references = controller.interfaces.windows.capture_references()
    desktop, gap = await collect_component(controller.port, "desktop image", controller.desktop_reader.read)
    if desktop is None or desktop["screenshot"] is None:
        return None, gap
    controller.desktop.record(desktop)
    return desktop, gap


class WindowsWindowSource(PreparedWindowSource):
    desktop_image = staticmethod(visible_desktop_image)
    replaceable_tree_roots = True

    @staticmethod
    def supplement_visual_result(image, member):
        """An occluded page can retain old pixels. PrintWindow can also return just the frame."""
        from io import BytesIO

        from computer_use.native.queries import reading_write_result
        from computer_use.protocol.captures import capture_metadata
        from PIL import Image

        if not reading_write_result.get():
            return False
        if image is None or member.get("detachedDocument") is True:
            return True
        if not (capture_metadata(image.image) or {}).get("stopReasons"):
            return False
        try:
            with Image.open(BytesIO(image.image), formats=["PNG"]) as pixels:
                # This is only a positive hint to add a tree. Even a real,
                # entirely blank canvas keeps its exact pixels and coordinates.
                w, h = pixels.size
                with pixels.crop((w // 12, h // 6, w - w // 12, h - h // 12)) as interior:
                    return interior.getcolors(1) is not None
        except (ValueError, OSError, Image.DecompressionBombError):
            return False

    @staticmethod
    def owned_window_notice(anchor, surfaces):
        """Fixed-title scope cannot show a separate HWND or loan out its refs."""
        if anchor is not None and any(item["window"] == anchor for item in surfaces) and any(
            item.get("parentState") == "known" and item.get("parent") == anchor and item["window"] != anchor
            for item in surfaces
        ):
            return "An owned window is open outside this exact window. Use the application scope to inspect it."
        return None

    @staticmethod
    def read_app_root(plan, directory, item, anchor, view):
        # UIA reads each HWND with its own strict scope. Reading the application
        # tree here would collect owned popups twice and confuse their pixel maps.
        return False

    @classmethod
    def input_member(cls, directory, item):
        # The caller already proved that the tree or window image belongs
        # to this exact member. Its HWND does not depend on UIA availability.
        if directory.get("focusedWindow") is not None:
            return super().input_member(directory, item)
        return (
            item["nativeWindow"] and directory.get("rootDiscoveryComplete") is True and not directory["stopReasons"]
            and len(directory["surfaces"]) == 1
        )

    @staticmethod
    def use_unselected_members(ui, request):
        return (
            request.related is not None
            and not request.related.window_family_only
            and request.view == "image"
            and not getattr(ui, "_strict_window", False)
            and bool(instance_state(ui).members)
        )

    @staticmethod
    def preserve_visual_view(view):
        return view == "image"
