# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Verify Spotlight through the public SDK. Opens one selected application and leaves it running."""

import argparse
import time

from computer_use import Computer
from computer_use.session.results import display_read_results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identifier", help="Bundle ID of an indexed application that is not running")
    parser.add_argument("--native", action="store_true", help="Disable global input and verify the native fallback")
    args = parser.parse_args()
    with (
        Computer(input_mode="foreground", allow_global_input=not args.native) as computer,
        display_read_results(lambda _: None),
    ):
        (entry,) = [item for item in computer.list_apps() if item.identifier == args.identifier]
        if entry.is_running:
            parser.error("Select an application that is not already running.")
        app = computer.app(entry.id)
        start = time.perf_counter()
        first = app.read(view="tree", full=True).text
        elapsed = (time.perf_counter() - start) * 1000
        (running,) = [item for item in computer.list_apps() if item.identifier == args.identifier and item.is_running]
        catalogue = computer.list_windows(app_name=running.display_name)
        assert any(w.app_id == running.id and w.app_is_foreground for w in catalogue.windows)
        assert "The selected application started." in first
        assert ("Launched via Spotlight." in first) == (not args.native)
        assert "The selected application started." not in app.read(view="tree", full=True).text
        print(f"{running.display_name} opened in {elapsed:.1f} ms. Verified foreground window and repeated read.")  # noqa: T201


if __name__ == "__main__":
    main()
