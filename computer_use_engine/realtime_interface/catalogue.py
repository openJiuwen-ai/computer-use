"""Application and window references remain local to their originating SDK connection."""

from collections.abc import Mapping

from .evidence import directory


class ToolError(ValueError):
    def __init__(self, reason, *, code, effect="none", activation=None):
        super().__init__(reason)
        self.code, self.effect, self.activation = code, effect, activation


class Catalogue:
    def __init__(self, computer):
        self.computer = computer
        self.catalog = None
        self.open_refs = {}
        self.listed_titles = {}

    def _apps(self):
        apps = list(self.computer.list_apps())
        self.catalog = apps
        return apps

    @staticmethod
    def _labels(app):
        return tuple(
            dict.fromkeys(
                filter(
                    None,
                    (
                        app.display_name,
                        *app.aliases,
                        app.identifier or str(app.id),
                    ),
                )
            )
        )

    def _app_row(self, app):
        ref = f"@app:{app.id}"
        self.open_refs[ref] = (app, None)
        row = {
            "name": app.display_name,
            "id": app.identifier or str(app.id),
            "appRef": ref,
            "running": app.is_running,
            "windowCount": app.visible_window_count,
        }
        aliases = [s for s in self._labels(app) if s not in (app.display_name, row["id"])]
        if aliases:
            row["aliases"] = aliases
        return row

    def _windows(self, apps):
        # One SDK query can contain several owners, including unrelated apps
        # with the same display name. Never distribute all titles to every owner.
        listings = {}
        groups = []
        for app in apps:
            name = app.display_name
            listing = listings.get(name)
            if listing is None:
                listing = self.computer.list_windows(app_name=name)
                listings[name] = listing
            owned = [w for w in listing.windows if w.app_id == app.id]
            groups.append((app, owned, listing.stop_reasons))
        return groups

    def _window_row(self, app, windows, partial):
        # Publish only references in an actual tool result. A directory read
        # used internally to choose an activation grants no other references.
        row = self._app_row(app)
        row["windows"] = []
        for window in windows:
            ref = f"@window:{window.window_ref}"
            self.open_refs[ref] = (app, window.window_ref)
            self.listed_titles[ref] = window.title
            row["windows"].append({"ref": ref, "title": window.title})
        if partial:
            row["partial"] = list(partial)
        return row

    def lookup(self, op, query):
        query = query.casefold()
        apps = [
            a
            for a in self._apps()
            if not query or query == f"@app:{a.id}" or any(query in s.casefold() for s in self._labels(a))
        ]
        if op == "list_apps":
            return [self._app_row(a) for a in apps]
        groups = self._windows([a for a in apps if a.is_running and (query or a.visible_window_count)])
        return [self._window_row(app, windows, partial) for app, windows, partial in groups if windows or partial]

    def _resolve_app(self, name, alternate=None, *, allow_lookup=False):
        def matches(apps, query):
            return {
                a.identifier or a.id for a in apps if any(query.casefold() == s.casefold() for s in self._labels(a))
            }

        found = matches(self.catalog or (), name) or matches(self._apps(), name)
        ambiguous_alias = False
        if not found and alternate:
            # Same catalog, before any SDK input. Never retry a launch.
            found = matches(self.catalog, alternate)
            if name == f"“{alternate}”":
                # Unlike "open app NAME", a stripped name must identify one catalog row.
                allow_lookup = False
                rows = [a for a in self.catalog if (a.identifier or a.id) in found]
                ambiguous_alias = len(rows) > 1
                if len(rows) == 1:
                    labels = (rows[0].display_name, *rows[0].aliases)
                    if not any(s and s.casefold() == alternate.casefold() for s in labels):
                        found.clear()  # Identifier alone is not a name.
            name = alternate
        if not found and allow_lookup:
            # A string selector lets the SDK check localized aliases not
            # published by the unfiltered catalog. No input has been sent.
            return None
        if not found:
            raise ToolError(
                f"No installed application matched {name!r}. Use one exact name, alias or identifier from list_apps.",
                code="app_not_found",
            )
        if len(found) > 1 or ambiguous_alias:
            raise ToolError(
                f"Multiple matches for {name!r}: {sorted(found, key=str)}",
                code="ambiguous_app",
                activation={"candidates": [self._app_row(a) for a in self.catalog if (a.identifier or a.id) in found]},
            )
        return found.pop()

    def _binding(self, name, alternate):
        if name.startswith(("@app:", "@window:")):
            if name not in self.open_refs:
                note = (
                    " Copy window=N from the current tree as open window=N. "
                    "Do not convert an observation ID into a list_windows reference."
                    if name.startswith("@window:")
                    else ""
                )
                raise ToolError(
                    f"No input reference {name!r} was listed in this turn.{note}",
                    code="unknown_reference",
                )
            info, window = self.open_refs[name]
            if window is not None:
                return info, window
            owners = [info]
        else:
            bundle = self._resolve_app(name, alternate, allow_lookup=True)
            matches = [a for a in self.catalog if (a.identifier or a.id) == bundle]
            owners = [a for a in matches if a.is_running] or matches
        if not owners:
            return None, None  # Let the SDK check an unpublished localized name.
        if len(owners) == 1:
            info = owners[0]
            if not (info.is_running and info.visible_window_count == 1):
                return info, None
        if owners[0].is_running:
            groups = self._windows(sorted(owners, key=lambda app: app.id))
            windows = [(app, w.window_ref) for app, owned, _ in groups for w in owned]
            if len(windows) == 1 and not any(partial for _, _, partial in groups):
                return windows[0]
            if len(owners) == 1:
                return owners[0], None
            rows = [self._window_row(*group) for group in groups]
        else:
            rows = [self._app_row(a) for a in owners]
        raise ToolError(
            f"{name!r} resolves to multiple applications without one unambiguous "
            "window. Names and bundle IDs do not select an instance. "
            "Reopening requires a unique running target for the installation.",
            code="ambiguous_app",
            activation={"candidates": rows},
        )

    def resolve(self, name, alternate):
        try:
            return self._binding(name, alternate)
        finally:
            self.catalog = None

    def activate(self, info, window, name):
        binding = self._app_row(info) if info else {"selector": name}
        try:
            result = self._open_target(info, window, binding)
        except Exception as exc:
            # A failed foreground switch must stop a batch before the next key.
            # Keep effects from the earlier reopen or activation attempt.
            prep = binding.get("preparation", {})
            changed = (
                binding.get("reopen") == "dispatched"
                or prep.get("activation", "notRequested") != "notRequested"
                or prep.get("raiseStatus") in ("requested", "unknown")
            )
            if changed and getattr(exc, "effect", "none") == "none":
                exc.effect = "possible"
            exc.activation = binding
            raise
        result["activation"] = binding
        return result

    def _open_target(self, info, window, binding):
        if window is not None:
            binding.update(method="Computer.show_window", windowRef=f"@window:{window}")
            if binding["windowRef"] in self.listed_titles:
                binding["listedTitle"] = self.listed_titles[binding["windowRef"]]
                binding["source"] = "list_windows"
            self.open_refs[binding["windowRef"]] = (info, window)
            shown = self.computer.show_window(window=window)
            return {
                "status": shown.status,
                "observation": shown.observation_status,
                "method": binding["method"],
            }
        # Foreground-mode App.read requests activation through the SDK. Do not
        # retry a failed launch through a shell command or a different transport.
        selector = info.id if info else binding["selector"]
        app = self.computer.app(selector)
        if info and info.is_running and info.visible_window_count == 0:
            binding["method"] = "App.reopen"
            result = app.reopen()
            binding["reopen"] = result.status
            if result.status not in {"verified", "dispatched"}:
                return {
                    "status": result.status,
                    "observation": result.observation_status,
                }
        binding["method"] = "App.read"
        try:
            observation = app.read(view="tree", visual="never")
        except Exception as exc:
            if info or getattr(exc, "code", None) != "element_not_found":
                raise
            raise ToolError(
                f"No exact name, alias or identifier in list_apps for {selector!r}. "
                f"The SDK also checked the selector and reported: {exc}",
                code=exc.code,
                effect=getattr(exc, "effect", "unknown"),
            ) from exc
        preparation = getattr(observation, "preparation", None)
        if isinstance(preparation, Mapping):
            binding["preparation"] = {
                key: preparation[key]
                for key in ("activation", "raiseStatus", "foreground", "redraw")
                if key in preparation
            }
        foreground = binding.get("preparation", {}).get("foreground")
        ambiguous = foreground is None and info and (info.visible_window_count or 0) > 1
        if foreground is False or ambiguous:
            # The input connection has just selected the application's current
            # document. Show that exact window, never the first catalogue entry.
            windows = directory(observation).get("windows", ())
            current = [w["ref"] for w in windows if w.get("current") and "ref" in w]
            if len(current) == 1:
                binding.update(
                    method="Computer.show_window",
                    source="App.read",
                    windowRef=f"window={current[0]}",
                )
                shown = self.computer.show_window(window=current[0])
                return {
                    "status": shown.status,
                    "observation": shown.observation_status,
                    "method": binding["method"],
                }
            if foreground is False:
                raise ToolError(
                    "The application did not come to the foreground. Use an exact window from list_windows.",
                    code="input_unavailable",
                )
        return {
            "status": "verified" if foreground is True else "dispatched",
            "observation": "available",
            "method": "App.read",
            **({} if info else {"selector": selector}),
        }
