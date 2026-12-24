# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Provider-specific recovery at window acquisition boundaries."""

from contextlib import asynccontextmanager

from computer_use.interaction.read.model import AppObservation


class WindowSource:
    foreground_read_warning = None
    selected_member = None
    replaceable_tree_roots = False

    @staticmethod
    def claim_layout_recovery(controller, changes, original, member, baseline, directory):
        return False

    @staticmethod
    def matches_anchored_modal(directory, item, target):
        return False

    @staticmethod
    def member_options(controller, ui, request, item, member_view, recollecting):
        return {}

    @staticmethod
    @asynccontextmanager
    async def prepared(controller, ui, directory, first, permitted):
        yield None

    @staticmethod
    def read_app_root(plan, directory, item, anchor, view):
        return True

    @staticmethod
    def input_member(directory, item):
        return directory.get("focusedWindow") == item["window"]

    @staticmethod
    def use_unselected_members(ui, request):
        return False

    @staticmethod
    def preserve_visual_view(view):
        return False

    @staticmethod
    def supplement_visual_result(image, member):
        return False

    @staticmethod
    def owned_window_notice(anchor, surfaces):
        return None

    @staticmethod
    def launch_receipt(first):
        return first.launch if isinstance(first, AppObservation) else None

    @staticmethod
    async def capture_omitted(controller, ui, error, view, full, on_observation):
        return None

    @staticmethod
    async def reconcile_close(controller, related, directory, error):
        return None

    @staticmethod
    async def desktop_image(controller, directory, ui):
        return None, None


def observation_source(platform):
    if platform == "macos":
        from .macos_content import MacWindowSource
        return MacWindowSource
    if platform == "windows":
        from .windows_content import WindowsWindowSource
        return WindowsWindowSource
    return WindowSource
