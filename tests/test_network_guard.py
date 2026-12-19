"""The test network guard: a test that reaches a host other than this machine fails."""

import os
import socket
import tempfile

import pytest

# RFC 5737 TEST-NET-1: never routed, so even a guard that is missing sends nothing to a real host.
OTHER_HOST = ("192.0.2.1", 9)


def test_connecting_to_another_host_is_refused() -> None:
    with socket.socket() as sock:
        sock.settimeout(0.2)
        with pytest.raises(RuntimeError, match="tests may not use the network"):
            sock.connect(OTHER_HOST)


def test_connect_ex_to_another_host_is_refused() -> None:
    with socket.socket() as sock:
        sock.settimeout(0.2)
        with pytest.raises(RuntimeError, match="tests may not use the network"):
            sock.connect_ex(OTHER_HOST)


def test_looking_up_another_host_name_is_refused() -> None:
    with pytest.raises(RuntimeError, match="tests may not use the network"):
        socket.getaddrinfo("api.anthropic.com", 443)


def test_the_refusal_names_the_host() -> None:
    with pytest.raises(RuntimeError, match="192.0.2.1"):
        socket.create_connection(OTHER_HOST, timeout=0.2)


def test_a_server_on_this_machine_still_works() -> None:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        with socket.create_connection(server.getsockname(), timeout=2):
            pass


def test_looking_up_localhost_still_works() -> None:
    assert socket.getaddrinfo("localhost", 80)


def test_a_unix_socket_still_works() -> None:
    # A short temporary directory: a socket path is limited to about 100 bytes.
    with tempfile.TemporaryDirectory() as directory:
        path = os.path.join(directory, "s.sock")
        with socket.socket(socket.AF_UNIX) as server:
            server.bind(path)
            server.listen()
            with socket.socket(socket.AF_UNIX) as client:
                client.connect(path)


@pytest.mark.allow_network
def test_the_allow_network_marker_lifts_the_guard() -> None:
    with socket.socket() as sock:
        sock.settimeout(0.2)
        with pytest.raises(OSError):
            sock.connect(OTHER_HOST)
