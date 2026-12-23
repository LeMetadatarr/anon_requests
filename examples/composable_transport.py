"""Compose anon_requests rotation with a custom transport.

``session_factory`` lets you supply any ``requests.Session`` subclass as the
underlying transport. Every rotated request goes through that transport, so you
get proxy/Tor rotation AND whatever the custom session adds (for example an
anti-bot session that bypasses Cloudflare via curl_cffi or FlareSolverr).

The factory is just a callable that returns a ``requests.Session``; no extra
dependency is required. Any ``requests.Session`` subclass works in its place.
"""

import requests

from anon_requests import ProxyType, RotatingProxySession


def make_session() -> requests.Session:
    # Replace this with `lambda: SomeCloudflareSession(...)` to route every
    # rotated request through an anti-bot transport. Any requests.Session
    # subclass works here.
    session = requests.Session()
    session.headers.update({"Accept-Language": "en-US,en;q=0.9"})
    return session


with RotatingProxySession(
    proxy_type=ProxyType.SOCKS5,
    session_factory=make_session,
) as session:
    for _ in range(5):
        response = session.get("https://ipecho.net/plain", timeout=5)
        print(response.text)
