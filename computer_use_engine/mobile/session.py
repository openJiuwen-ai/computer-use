# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Attach one mobile pipeline to the SDK's normal Computer and session executor."""

from computer_use import Computer
from computer_use.client.computer import computer_for_controller, executor_for_controller
from computer_use.client.factory import session_controller
from computer_use.interaction.requests import ComputerInput
from computer_use.native.contracts import Intent
from computer_use.session.operations import operation


def open_phone(port, pipeline, start):
    """Reserve the device on the owning executor and release it if setup fails."""
    controller = session_controller(port)
    phone = computer_for_controller(controller)
    try:
        controller.pipeline = pipeline(controller)
        controller.interfaces = controller.pipeline.interfaces
        executor_for_controller(controller).run(lambda: operation(start))
    except BaseException:
        phone.close()
        raise
    return phone


def phone_controller(phone):
    """Extract the controller only from a real SDK handle, never a lookalike."""
    match phone:
        case Computer(_controller=controller):
            return controller
        case _:
            raise TypeError("Expected a connected phone Computer")


def run_on_phone(phone, task):
    """Run a backend operation on the same event loop as the mobile session."""
    return executor_for_controller(phone_controller(phone)).run(task)


def device_action(phone, device_type, name, **arguments):
    """Dispatch a device gesture through the same global input request as Computer."""
    controller = phone_controller(phone)
    if not isinstance(controller.port, device_type):
        raise TypeError(f"This gesture requires a {device_type.platform} Computer")
    intent = Intent("action", {"action": name, **arguments}, global_input=True)
    return run_on_phone(phone, lambda: operation(lambda: controller.run(ComputerInput(intent, ()))))
