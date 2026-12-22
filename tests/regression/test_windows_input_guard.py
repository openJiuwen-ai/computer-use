# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A supervisor owns just one SDK input connection, never the launching process's environment."""

import io
import os
import subprocess
from types import SimpleNamespace

import pytest
from computer_use import windows_guard


class Owner:
    pid = 1234

    def __init__(self, message=b"a" * 32 + b"\r\n", status=0):
        self.stdin = io.BytesIO()
        self.stdout = io.BytesIO(message)
        self.status = status
        self.retired = False

    def wait(self, timeout):
        assert self.stdin.closed and timeout > 0
        self.retired = True
        return self.status


def prepare(monkeypatch, owner):
    monkeypatch.setattr(windows_guard, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(windows_guard, "_start", lambda: owner)


def test_private_owner_lifetime_and_child_environment(monkeypatch):
    owner = Owner()
    prepare(monkeypatch, owner)
    key = "COMPUTER_USE_WINDOWS_INPUT_GUARD"
    monkeypatch.setenv(key, "previous")
    with windows_guard.windows_input_guard() as env:
        assert env[key] == f"{owner.pid}:" + "a" * 32
        assert os.environ[key] == "previous" and not owner.stdin.closed
    assert owner.retired and owner.stdout.closed and os.environ[key] == "previous"


@pytest.mark.parametrize("message", [b"", b"other driver\n", b"z" * 32 + b"\n"])
def test_invalid_guard_handshake_is_never_forwarded(monkeypatch, message):
    owner = Owner(message)
    prepare(monkeypatch, owner)
    with pytest.raises(RuntimeError, match="handshake"), windows_guard.windows_input_guard():
        pytest.fail("an unconfirmed host was published")
    assert owner.retired and owner.stdout.closed


def test_guard_failure_does_not_erase_client_failure(monkeypatch):
    owner = Owner(status=2)
    prepare(monkeypatch, owner)
    with pytest.raises(ValueError, match="original") as result, windows_guard.windows_input_guard():
        raise ValueError("original")
    assert owner.retired and "cleanup" in result.value.__notes__[0]


def test_guard_error_on_unconfirmed_cleanup(monkeypatch):
    owner = Owner(status=2)
    prepare(monkeypatch, owner)
    with pytest.raises(RuntimeError, match="cleanup"), windows_guard.windows_input_guard():
        pass
    assert owner.retired


def test_other_platforms_do_not_launch_a_driver(monkeypatch):
    monkeypatch.setattr(windows_guard, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: pytest.fail("unexpected child"))
    with pytest.raises(RuntimeError, match="Windows"), windows_guard.windows_input_guard():
        pass
