# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Session discovery and pure working-window selection for the v5 read chain.

No launch, focus, screenshot, or legacy readApp bootstrap occurs here. A native-
only window remains a valid visual target even when it has no AX root.
"""

from enum import Enum

from computer_use.errors import ComputerUseError
from computer_use.native.contracts import Binding

WINDOWS_APPLICATION_LOOKUP = "nativeWindowsApplicationLookup"


class _WindowsLaunchLookupRequired(ComputerUseError):
    """A partial running catalogue calls for a targeted Windows lookup."""


def select_or_query_application(directory, selector, capabilities, *, lookup_installed):
    """Select from the catalogue or supply the provider's precise follow-up query."""
    can_lookup = (
        lookup_installed and WINDOWS_APPLICATION_LOOKUP in capabilities
        and directory.get("platform") == "windows" and directory.get("scope") == "runningWindows"
    )
    try:
        return select_application(directory, selector, allow_catalogue_lookup=can_lookup), None
    except ComputerUseError as error:
        if not can_lookup or error.effect != "none":
            raise
        if error.code != "element_not_found" and (not isinstance(error, _WindowsLaunchLookupRequired)):
            raise
        return None, {"kind": "applications", "launchSelector": selector}


def _refuse(code, detail, target="working window"):
    raise ComputerUseError(
        dict(
            code=code,
            effect="none",
            target=target,
            detail=detail,
        )
    )


def _running_match(directory, installation):
    """Declared catalogue/window hints select an identity; they never merge it.

    Keys are opaque native facts, not a guessed executable or name. A shared
    key cannot distinguish launch recipes, and several processes remain a
    choice for the caller even if their window classes are equal.
    """
    if installation["isRunning"]:
        return dict(installation)
    keys = set(installation.get("matchKeys", []))
    running = [
        item for item in directory["applications"] if item["isRunning"] and keys.intersection(item.get("matchKeys", []))
    ]
    if not running:
        return dict(installation)
    if directory["stopReasons"]:
        _refuse(
            "observation_incomplete",
            "Application discovery is partial; running application identity is unresolved.",
            "application",
        )
    observed_keys = keys.intersection(key for item in running for key in item.get("matchKeys", []))
    recipes = [
        item
        for item in directory["applications"]
        if not item["isRunning"] and observed_keys.intersection(item.get("matchKeys", []))
    ]
    if len(running) != 1 or len(recipes) != 1:
        _refuse(
            "ambiguous_target",
            "Declared window identity has ambiguous running application and installation matches.",
            "application",
        )
    return dict(running[0])


def select_application(directory, selector, *, allow_catalogue_lookup=False):
    """Resolve observed facts in Python; selection never starts an application."""
    if not isinstance(selector, str) or not selector.strip():
        raise ValueError("A nonempty application selector is required")
    entries = directory["applications"]
    if "launchSelector" in directory:
        if not allow_catalogue_lookup or directory["launchSelector"] != selector:
            _refuse(
                "invalid_request", "Windows launch candidates require an explicit lookup for this selector.",
                "application",
            )
        if directory["stopReasons"]:
            _refuse("observation_incomplete", directory["stopReasons"][0], "application")
        if len(entries) == 1:
            return dict(entries[0])
        if not entries:
            _refuse(
                "element_not_found",
                f"No Windows launch entry matches {selector}. Use the Start menu name.",
                "application",
            )
        choices = ", ".join(f"{item['displayName']} ({item['identifier'] or item['path']})" for item in entries)
        _refuse(
            "ambiguous_target",
            f"Several Windows apps match {selector}. Choose an application ID: {choices}.",
            "application",
        )
    exact = [item for item in entries if item["id"] == selector]
    if exact:
        return _running_match(directory, exact[0])
    windows = [item for item in entries if selected_window(item, selector) is not None]
    if len(windows) == 1:
        return dict(windows[0])
    # Exact native identifiers/paths outrank names. Declared alternate names
    # only broaden discovery; they never bind or merge application lifetimes.
    name = selector.strip().casefold()
    matches = (
        list(entries)
        if directory.get("path") == selector
        else [item for item in entries if selector in (item["identifier"], item["path"])]
    )
    if not matches and not selector.startswith("/"):
        matches = []
        for item in entries:
            if any(value.casefold() == name for value in [item["displayName"], *item.get("aliases", [])]):
                matches.append(item)
    active = [item for item in matches if item["isRunning"]]
    matches = active or matches
    if directory["stopReasons"]:
        if allow_catalogue_lookup and not matches:
            raise _WindowsLaunchLookupRequired(
                {
                    "code": "observation_incomplete",
                    "effect": "none",
                    "target": "application",
                    "detail": "Application discovery is partial; the Windows selector requires a targeted lookup.",
                }
            )
        # Only a conflicting observation can undo a live Windows match.
        # UIA may omit another subtree or even the whole name supplement.
        # Preserve the running instance token, never manufacture a launch
        # entry or select an inaccessible process from its name alone.
        running_windows = directory.get("platform") == "windows" and directory.get("scope") == "runningWindows"
        if running_windows and len(active) == 1:
            selected = active[0]
            conflicts = any(
                row["name"].casefold() == name and row["application"] != selected["id"]
                for row in directory.get("nativeProcessNames", ())
            )
            if selected["identifier"] == selector or not conflicts:
                return dict(selected)
        # Multiple actual matches go through normal disambiguation below.
        if not running_windows or len(active) < 2:
            _refuse(
                "observation_incomplete",
                "Application discovery is partial; application identity is unresolved.",
                "application",
            )
    if len(matches) != 1:
        if not matches and directory.get("scope") == "runningWindows":
            if allow_catalogue_lookup:
                _refuse("element_not_found", f"No observed running window matches {selector}.", "application")
            _refuse(
                "element_not_found",
                "No observed running window matches "
                + selector
                + ". Discovery scope: running windows. Installed-application discovery and launch: unavailable.",
                "application",
            )
        detail = "Application selector has no unique match: " + selector
        if matches and directory.get("platform") == "macos":
            detail += (
                ". Use computer.list_windows(app_name=...) with the exact display name, "
                "then read the intended app_id and window_ref."
            )
        _refuse("ambiguous_target" if matches else "element_not_found", detail, "application")
    return _running_match(directory, matches[0])


def applications_query(selector=None, *, installation=None, capabilities=()):
    """Pass exact paths, retained installations or a running identity hint after negotiation."""
    query = dict(kind="applications")
    if installation is not None:
        if "nativeApplicationPath" in capabilities or WINDOWS_APPLICATION_LOOKUP in capabilities:
            query["installation"] = installation
    elif selector is not None:
        if selector.startswith("/"):
            if "nativeApplicationPath" in capabilities:
                query["path"] = selector
        elif "nativeRunningApplicationHint" in capabilities:
            query["runningHint"] = selector
    return query


def selected_window(application, selector):
    """Resolve only the exact native window selector, never a title or ordinal."""
    matches = [item["window"] for item in application.get("windows", []) if item["selector"] == selector]
    if len(matches) > 1:
        _refuse("ambiguous_target", "The observed window selector has conflicting identities.")
    return matches[0] if matches else None


def select_surface(directory, window=None, *, follow_modal=True):
    """Select a fixed root and a confirmed modal view, preserving unknown owners."""
    entries = {item["window"]: item for item in directory["surfaces"]}
    if window is not None:
        if window not in entries:
            _refuse("stale_target", "The selected working window is not in this observation.")
        root = window
    else:
        if any(item["parentState"] == "unknown" for item in entries.values()):
            _refuse(
                "observation_incomplete",
                "Some windows have unknown ownership; implicit window selection is unresolved.",
            )
        for key in entries:
            seen, current = set(), key
            while current is not None:
                if current not in entries or current in seen:
                    _refuse(
                        "observation_incomplete",
                        "Window ownership is incomplete or cyclic; implicit window selection is unresolved.",
                    )
                seen.add(current)
                current = entries[current]["parent"]
        candidates = [key for key, item in entries.items() if item["parent"] not in entries and item["kind"] != "menu"]
        if len(candidates) != 1:
            code = "ambiguous_target" if len(candidates) > 1 else "observation_incomplete"
            _refuse(code, "The window directory has no unique root.")
        if directory["stopReasons"]:
            _refuse(
                "observation_incomplete",
                "Window directory is incomplete; root uniqueness is unknown.",
            )
        root = candidates[0]
    view, visited = root, {root}
    if follow_modal:
        while True:
            children = [key for key, item in entries.items() if item["parent"] == view and item["modal"] is True]
            if len(children) > 1:
                _refuse("ambiguous_target", "Several confirmed modal children match the requested view.")
            if not children:
                break
            view = children[0]
            if view in visited:
                _refuse("observation_incomplete", "The native window ownership relationships contain a cycle.")
            visited.add(view)
    selected = entries[view]
    return Binding(directory["session"], entries[root]["instance"], root, selected["surface"], selected["node"])


def complete_surface_directory(directory):
    """Only a complete enumeration can supply negative window-lifetime evidence."""
    return not directory.get("stopReasons") and directory.get("rootDiscoveryComplete", True)


class SurfaceReadProfile(Enum):
    """The immutable directory intent, independent of native worker isolation."""

    ACCESSIBILITY = "accessibility"
    VISUAL = "visual"
    RESPONSE = "response"


def surfaces_query(application, *, profile=SurfaceReadProfile.ACCESSIBILITY, capabilities=(), root_window=None):
    """Optional read-isolation flags require the driver's declared contract."""
    if not isinstance(profile, SurfaceReadProfile):
        raise ValueError("A typed surface read profile is required")
    query = dict(kind="surfaces", application=application)
    if profile is SurfaceReadProfile.RESPONSE:
        if root_window is not None and "nativeResponseCatalogueV1" in capabilities:
            # This window limits only the optional comparison. A strict
            # catalogue root would hide new independent windows.
            query.update(profile="response", responseWindow=root_window)
        return query
    if root_window is not None:
        query["rootWindow"] = root_window
    if profile is SurfaceReadProfile.VISUAL:
        if "nativeVisualSurfaceQuery" in capabilities:
            query["profile"] = "visual"
        elif "nativeReadIsolation" in capabilities:
            # Existing Windows wire/worker contract remains unchanged.
            query["includeAccessibility"] = False
    return query
