"""Desktop application activation. These tests never start a native driver."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from computer_use.realtime_interface.catalogue import Catalogue, ToolError


def running_app(count):
    return SimpleNamespace(
        id=7,
        identifier="editor.exe",
        display_name="Editor",
        aliases=("Write",),
        is_running=True,
        visible_window_count=count,
    )


def desktop(info=None, *, foreground):
    computer = Mock()
    computer.list_apps.return_value = [] if info is None else [info]
    computer.app.return_value.read.return_value = SimpleNamespace(
        preparation={"foreground": foreground, "activation": "requested", "raiseStatus": "requested"}
    )
    computer.show_window.return_value = SimpleNamespace(status="verified", observation_status="available")
    return Catalogue(computer)


class CatalogueTests(TestCase):
    def test_multi_window_foreground_read_does_not_reactivate_a_document(self):
        apps = desktop(running_app(2), foreground=True)
        apps.lookup("list_apps", "")
        info, window = apps.resolve("@app:7", None)
        with patch("computer_use.realtime_interface.catalogue.directory") as directory:
            result = apps.activate(info, window, "@app:7")
        assert result["status"] == "verified"
        apps.computer.app.assert_called_once_with(7)
        apps.computer.app.return_value.read.assert_called_once_with(view="tree", visual="never")
        directory.assert_not_called()
        apps.computer.show_window.assert_not_called()

    def test_open_unlisted_application_uses_sdk_launch_once(self):
        apps = desktop(foreground=True)
        result = apps.activate(*apps.resolve("Installed App", None), "Installed App")
        assert result["status"] == "verified"
        apps.computer.app.assert_called_once_with("Installed App")
        apps.computer.app.return_value.read.assert_called_once()
        apps.computer.show_window.assert_not_called()

    def test_denied_activation_recovers_the_selected_window(self):
        apps = desktop(running_app(2), foreground=False)
        windows = [{"ref": 10, "current": False}, {"ref": 42, "current": True}]
        with patch("computer_use.realtime_interface.catalogue.directory", return_value={"windows": windows}):
            result = apps.activate(*apps.resolve("Write", None), "Write")
        assert result["status"] == "verified"
        apps.computer.show_window.assert_called_once_with(window=42)

    def test_denied_activation_without_a_current_window_stops_the_batch(self):
        apps = desktop(running_app(2), foreground=False)
        windows = [{"ref": 10, "current": False}, {"ref": 42, "current": False}]
        with (
            patch("computer_use.realtime_interface.catalogue.directory", return_value={"windows": windows}),
            self.assertRaises(ToolError) as error,
        ):
            apps.activate(*apps.resolve("Write", None), "Write")
        assert (error.exception.code, error.exception.effect) == ("input_unavailable", "possible")
        assert error.exception.activation["preparation"]["foreground"] is False
        apps.computer.show_window.assert_not_called()

    def test_reopen_does_not_turn_a_failed_foreground_read_into_success(self):
        apps = desktop(running_app(0), foreground=False)
        app = apps.computer.app.return_value
        app.reopen.return_value = SimpleNamespace(status="dispatched")
        app.read.side_effect = RuntimeError("no foreground window")
        with self.assertRaisesRegex(RuntimeError, "no foreground window") as error:
            apps.activate(*apps.resolve("Editor", None), "Editor")
        assert error.exception.activation["reopen"] == "dispatched"
        assert error.exception.effect == "possible"
        app.reopen.assert_called_once_with()
        apps.computer.show_window.assert_not_called()
