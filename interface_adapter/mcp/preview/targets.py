"""Bind a viewer to the last app or window selected by a public SDK operation."""

import logging
from uuid import uuid4
from weakref import WeakKeyDictionary

_LOG = logging.getLogger(__name__)


class PreviewTargets:
    def __init__(self, publish):
        self.publish = publish
        self.connection = self.surface = self.application = self.token = None
        self._owners = WeakKeyDictionary()
        self._publish_pending = False

    def remember(self, connection, directory):
        """Index facts from existing discovery without changing what the user sees."""
        if "nativeApplicationPreviewV1" not in connection.capabilities:
            return
        kind = directory["kind"]
        if kind == "surfaceBatch":
            for entry in directory["entries"]:
                if "result" in entry:
                    self.remember(connection, entry["result"])
        elif kind == "windowCatalogue":
            owners = self._owners.setdefault(connection, {})
            owners.update((row["window"]["surface"], row["selector"]) for row in directory["windows"])
        elif kind in ("surfaces", "roots"):
            owners = self._owners.setdefault(connection, {})
            owners.update((row["surface"], directory["application"]) for row in directory[kind])

    def select(self, connection, surface, application=None):
        capabilities = getattr(connection, "capabilities", ())
        unavailable = (
            getattr(connection, "isolated_desktop", False) is True and "nativeWindowPreviewV1" not in capabilities
        )
        if unavailable:
            surface = application = None
        elif "nativeApplicationPreviewV1" in capabilities:
            application = application or self._owners.get(connection, {}).get(surface)
        else:
            application = None
        if not application and not surface:
            if self.connection is not None and (
                unavailable
                or getattr(connection, "isolated_desktop", False) != getattr(self.connection, "isolated_desktop", False)
            ):
                # An unscoped action on another desktop has no window to show.
                self.configure(None)
                self.connection = self.surface = self.application = self.token = None
                self._publish()
            return
        changed = connection is not self.connection or application != self.application or (
            application is None and surface != self.surface
        )
        if self.connection is not connection:
            self.configure(None)
        self.connection, self.surface, self.application = connection, surface, application
        if changed:
            self.token = uuid4().hex
        elif not self._publish_pending:
            return
        self._publish()

    def _publish(self):
        try:
            self.publish(self.token, self.application is not None)
        except Exception:  # noqa: BLE001 - a viewer callback does not own SDK calls or driver cleanup
            self._publish_pending = True
            _LOG.debug("Preview target delivery failed", exc_info=True)
        else:
            self._publish_pending = False

    def retired(self, connection):
        if "nativeApplicationPreviewV1" in getattr(connection, "capabilities", ()):
            self._owners.pop(connection, None)
        if self.connection is connection:
            self.configure(None)
            self.connection = self.surface = self.application = self.token = None
            self._publish()

    def configure(self, output):
        if self.connection is None or (output and output["target"] != self.token):
            return
        scope = {"application": self.application} if self.application else {"surface": self.surface}
        try:
            self.connection.configure_preview(dict(scope, port=output["port"], key=output["key"]) if output else None)
        except Exception:  # noqa: BLE001 - retiring a disconnected preview must not block SDK cleanup
            _LOG.debug("Preview producer configuration failed", exc_info=True)
