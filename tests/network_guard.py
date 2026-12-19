"""The network guard, loaded for every test run by `-p network_guard` in pyproject.toml.

No test may reach a host other than this machine.

The guard patches the socket layer, so it also catches a provider SDK or `urllib` that
bypasses `httpx`. A test that needs the network marks itself `@pytest.mark.allow_network`.
Connections to this machine (loopback and Unix sockets) are always allowed.
"""

import ipaddress
import socket
from collections.abc import Iterator
from typing import Any

import pytest

_REAL_GETADDRINFO = socket.getaddrinfo


def _is_this_machine(host: object) -> bool:
    if host is None or host == "" or host == b"":
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if not isinstance(host, str):
        return False
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def _refuse(host: object) -> RuntimeError:
    return RuntimeError(
        f"tests may not use the network: {host!r}. Use a fake model or httpx.MockTransport, "
        "or mark the test @pytest.mark.allow_network."
    )


def _check_address(address: object) -> None:
    # A Unix socket address is a path, not a (host, port) tuple.
    if isinstance(address, tuple) and not _is_this_machine(address[0]):
        raise _refuse(address[0])


@pytest.fixture(autouse=True)
def _block_network(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    if request.node.get_closest_marker("allow_network") is not None:
        yield
        return

    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def connect(self: socket.socket, address: Any) -> None:
        _check_address(address)
        real_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> int:
        _check_address(address)
        return real_connect_ex(self, address)

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if not _is_this_machine(host):
            raise _refuse(host)
        return _REAL_GETADDRINFO(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    yield
