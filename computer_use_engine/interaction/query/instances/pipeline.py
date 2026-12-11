# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Discover application scopes and lightweight visible-window summaries."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computer_use.diagnostics import local_failure
from computer_use.identity import FrozenRecord
from computer_use.session.interfaces import ApplicationEntry

if TYPE_CHECKING:
    from computer_use.interaction.read.acquisition.directory.service import NativeDirectory
    from computer_use.session.interfaces import ApplicationReferences
    from computer_use.session.windows import WindowReferences
    from computer_use.types import AppInfo


class ApplicationDiscoveryPipeline:
    """Publish application choices independently of AX/window discovery.

    The native application directory supplies installed/running identity. Window
    counts and example titles do not allocate window references.
    """

    def __init__(
        self, directory: NativeDirectory, references: ApplicationReferences, windows: WindowReferences
    ) -> None:
        self.directory, self.references, self.windows = directory, references, windows

    async def run(self) -> list[AppInfo]:
        """Publish application choices; concrete windows have their own references."""
        directory = await self.directory.applications(include_ended=True, window_summary=True)
        self.windows.retire_applications(directory["session"], directory.get("endedApplications", ()))
        result = []
        for application in directory["applications"]:
            entry = ApplicationEntry(
                directory["session"],
                application["id"],
                application["displayName"],
                application["isRunning"],
                application.get("identifier"),
            )
            ref = self.references.publish(entry)
            summary = application.get("windowSummary")
            count = summary["count"] if summary is not None else None
            titles = []
            for title in summary["titles"] if summary else ():
                title = " ".join(title.split())
                if title:
                    titles.append(title[:63] + "…" if len(title) > 64 else title)
            display = f"app={ref} {entry.display_name!r}" + (" (running)" if entry.running else "")
            if count is not None:
                display += f" · {count} window" + ("" if count == 1 else "s")
                if titles:
                    display += " " + ", ".join(repr(title) for title in titles)
            result.append(
                FrozenRecord(
                    {
                        "id": ref,
                        "display_name": entry.display_name,
                        "is_running": entry.running,
                        "identifier": entry.identifier,
                        "aliases": tuple(application.get("aliases", ())),
                        "visible_window_count": count,
                        "window_titles": tuple(titles),
                    },
                    display=display,
                )
            )
        if not result and directory["stopReasons"]:
            raise local_failure(
                "application discovery is incomplete: " + "; ".join(directory["stopReasons"]),
                "observation_incomplete",
            )
        return result
