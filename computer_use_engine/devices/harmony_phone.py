# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Control a HarmonyOS phone through the separately installed HDC adapter."""

try:
    from computer_use_harmonyos import connect, go_back, show_home_screen, swipe
except ModuleNotFoundError as error:
    if error.name != "computer_use_harmonyos":
        raise
    raise ModuleNotFoundError(
        "HarmonyOS requires openjiuwen-computeruse-harmonyos. Install the adapter from os_adapter/harmonyos.",
        name=error.name,
    ) from error

__all__ = ["connect", "go_back", "show_home_screen", "swipe"]
