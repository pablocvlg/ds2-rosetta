"""Hermetic tests: no LLM key, no .env, no network, no real sleeping."""

import os
import socket
import time

import pytest

_real_connect = socket.socket.connect
_real_connect_ex = socket.socket.connect_ex


class NetworkBlocked(RuntimeError):
    pass


def _check(sock: socket.socket, address) -> None:
    if sock.family in (socket.AF_INET, socket.AF_INET6):
        raise NetworkBlocked(f"Tests must not use the network: connect to {address!r}")


def _no_sleep(seconds):
    raise AssertionError(f"Tests must not sleep (asked for {seconds} s)")


def _blocked_connect(sock, address):
    _check(sock, address)
    return _real_connect(sock, address)


def _blocked_connect_ex(sock, address):
    _check(sock, address)
    return _real_connect_ex(sock, address)


@pytest.fixture(autouse=True)
def hermetic(monkeypatch, tmp_path):
    for name in list(os.environ):
        if name.startswith("ROSETTA_") or name in ("ANTHROPIC_API_KEY", "MOCK_API_KEY"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("ROSETTA_LLM_PROVIDER", "template")
    monkeypatch.setenv("ROSETTA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(socket.socket, "connect", _blocked_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", _blocked_connect_ex)
    monkeypatch.setattr(time, "sleep", _no_sleep)
