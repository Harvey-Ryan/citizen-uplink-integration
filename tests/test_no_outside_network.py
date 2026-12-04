"""The conftest network guard: no test reaches outside this machine.

CI's Windows runners used to send a fake token to the real ASOP API on every
run (a worker a test started fell back to the real request). The session-wide
``no_outside_network`` fixture refuses lookups and connections to anything but
loopback, and ``_no_outside_network_in_this_test`` fails the test they came
from. These tests check both halves, then empty the record so they pass.
"""

import http.server
import socket
import threading
import urllib.error
import urllib.request

import pytest


def test_a_name_lookup_outside_is_refused(outside_network_attempts):
    with pytest.raises(OSError):
        socket.getaddrinfo("asop.f919.org", 443)
    assert [target for _test, target in outside_network_attempts] == ["asop.f919.org"]
    del outside_network_attempts[:]


def test_a_connection_to_an_outside_address_is_refused(outside_network_attempts):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(OSError):
            sock.connect(("203.0.113.7", 443))  # TEST-NET-3, never routed
        assert sock.connect_ex(("203.0.113.7", 443)) != 0
    finally:
        sock.close()
    assert [target for _test, target in outside_network_attempts] == [
        "203.0.113.7:443",
        "203.0.113.7:443",
    ]
    del outside_network_attempts[:]


def test_urlopen_to_the_real_api_reads_as_offline(outside_network_attempts):
    """What the app's request_json sees: a URLError, which it already treats
    as ASOP being unreachable."""
    with pytest.raises(urllib.error.URLError):
        urllib.request.urlopen("https://asop.f919.org/api/desktop/me", timeout=5)
    assert outside_network_attempts, "the attempt was not recorded"
    assert all(test and test.endswith(
        "test_urlopen_to_the_real_api_reads_as_offline"
    ) for test, _target in outside_network_attempts)
    del outside_network_attempts[:]


def test_a_local_server_still_works(outside_network_attempts):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        for host in ("127.0.0.1", "localhost"):
            with urllib.request.urlopen(f"http://{host}:{port}/", timeout=5) as resp:
                assert resp.read() == b"ok"
    finally:
        server.shutdown()
        server.server_close()
    assert outside_network_attempts == []


@pytest.mark.parametrize(
    "host, local",
    [
        (None, True),
        ("", True),
        ("localhost", True),
        (b"localhost", True),
        ("127.0.0.1", True),
        ("127.5.5.5", True),
        ("::1", True),
        ("[::1]", True),
        ("asop.f919.org", False),
        ("api.github.com", False),
        ("10.0.0.1", False),
        ("0.0.0.0", False),
    ],
)
def test_what_counts_as_this_machine(host, local):
    from conftest import _is_local

    assert _is_local(host) is local


def test_no_proxy_carries_a_request_past_the_guard():
    """A proxy on 127.0.0.1 is local, so urllib would connect to it and the
    request would leave through it unseen. The guard switches proxies off."""
    import os

    for name in ("http_proxy", "https_proxy", "all_proxy"):
        assert name not in os.environ and name.upper() not in os.environ
    assert urllib.request.getproxies() == {}
