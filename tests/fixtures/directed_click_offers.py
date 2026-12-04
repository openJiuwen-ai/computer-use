# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from computer_use.native.contracts import (
    Binding,
    Channel,
    ClickOffer,
    Facts,
    Knowledge,
    Primitive,
)


def button_facts():
    yes = Knowledge.YES
    press = Primitive(
        "press",
        "native_action",
        Channel.OBJECT,
        yes,
        yes,
        action="AXPress",
        click=ClickOffer("macos.axAction.AXPress", "semantic", "object_action", "ready"),
    )
    offer = ClickOffer(
        "macos.windowDirected.v1", "pointer", "surface_pointer", "ready", preference_profile="windowDirectedPreferred"
    )
    pointer = Primitive("mouse", "pointer_sequence", Channel.POINTER, yes, yes, click=offer)
    return Facts(
        Binding("s", "app", "doc", "surface", "control"),
        "observation",
        "button",
        yes,
        yes,
        yes,
        (),
        (press, pointer),
        platform="macos",
        native_role="AXButton",
        actions_complete=True,
    )
