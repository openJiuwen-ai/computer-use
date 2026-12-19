# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check one authorized phone without launching an app, injecting input or printing private UI data."""

import argparse
import asyncio
import json
import re
import sys

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.mobile.session import phone_controller
from computer_use.protocol.png import png_size
from computer_use.session.images import presented_capture
from computer_use.session.results import display_read_results

from . import connect
from .device import _BOOT_ID, _BOOT_UUID
from .hdc import Hdc, is_tcp_key


async def wifi_from_usb(serial, executable):
    """Read the phone's current WLAN endpoint. Never switch debugging modes or guess a port."""
    usb = Hdc(serial, executable)
    data = await usb.shell(
        "wifiAddress",
        f"{_BOOT_ID}; "
        """printf '%s\\n' "$(param get persist.hdc.mode 2>/dev/null)" "$(param get persist.hdc.port 2>/dev/null)"; """
        "ip -4 addr show wlan0 2>/dev/null; true",
    )
    boot, _, rest = data.partition("\n")
    mode, _, rest = rest.partition("\n")
    port, _, links = rest.partition("\n")
    addresses = re.findall(r"\binet\s+([0-9.]+)/", links)
    endpoint = f"{addresses[0]}:{port.strip()}" if len(addresses) == 1 else ""
    if mode.strip() == "usb" or not is_tcp_key(endpoint) or not _BOOT_UUID.fullmatch(boot):
        raise local_failure(
            "Check Wireless debugging on the phone or specify --wifi IPv4:port directly", "input_unavailable"
        )
    return endpoint, boot.lower()


# The diagnostic emits only aggregate counts, never the SDK’s default UI output.
@display_read_results(lambda _: None)
def check(phone):
    report = {}
    try:
        report["applications"] = len(phone.list_apps())
    except ComputerUseError as error:
        report["directory_error"] = error.code
    try:
        result = phone.read(view="both", full=True)
        report["element_refs"] = len(re.findall(r"(?m)^\[\d+\] ", result.text))
        if result.screenshot:
            size = png_size(presented_capture(result.screenshot))
            report["screen_pixels"] = [size["width"], size["height"]]
    except ComputerUseError as error:
        report["observation_error"] = error.code
    complete = all(report.get(key) for key in ("applications", "element_refs", "screen_pixels"))
    return {"status": "ok" if complete else "partial", **report}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m computer_use_harmonyos", description=__doc__)
    parser.add_argument("serial", help="One HDC connect key or the IPv4:port shown in Wireless debugging")
    parser.add_argument(
        "--wifi", action="store_true", help="Use a USB key or IPv4:port to verify Wi-Fi without reading the screen"
    )
    parser.add_argument("--hdc", default="hdc", help="Path to the HDC executable")
    args = parser.parse_args(argv)
    serial, expected_boot = args.serial, None
    try:
        if args.wifi and not is_tcp_key(serial):
            if ":" in serial:
                parser.error("--wifi expects a USB key or IPv4:port")
            serial, expected_boot = asyncio.run(wifi_from_usb(serial, args.hdc))
        with connect(serial, hdc=args.hdc, allow_global_input=False, keep_awake=False) as phone:
            report = {"status": "ok", "transport": "tcp"} if args.wifi else check(phone)
            if expected_boot:
                if phone_controller(phone).port.boot_id != expected_boot:
                    raise local_failure("Wi-Fi target does not match the current USB phone", "stale_target")
                report["endpoint"] = serial
    except ComputerUseError as error:
        report = {"status": "error", "connection": error.code}
        if args.wifi:
            report["detail"] = error.detail
    json.dump(report, sys.stdout)
    return {"ok": 0, "partial": 2, "error": 1}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
