# Quickstart — zero to hero

`anon_requests` makes HTTP requests from a *different IP every time* — either
through scraped public proxies or through Tor. Every session behaves like
`requests`: `.get()/.post()/...` return ordinary `requests.Response` objects.

## 1. Install

```bash
pip install anon_requests
pip install 'anon_requests[tor]'    # for the Tor sessions
```

Tor features additionally need a working `tor` binary on the host (the library
can launch one for you) and the `stem` control library, which the `tor` extra
installs.

## 2. The mental model

Two ways to hide your IP, two families of session:

| You want… | Use |
|---|---|
| a fresh **public proxy** each request | `RotatingProxySession` |
| one proxy, pinned for the session | `ProxySession` |
| route through **Tor**, new circuit each request | `RotatingTorSession` |
| route through Tor, one circuit | `TorSession` |

All of them subclass a small `BaseSession` that **wraps** a `requests.Session`
and swaps identity by re-binding the proxy / requesting a new Tor circuit.

## 3. Rotating proxies (zero setup)

```python
from anon_requests import RotatingProxySession, ProxyType

# validate=True checks each scraped proxy works first (slower, more reliable)
with RotatingProxySession(proxy_type=ProxyType.SOCKS5, validate=True) as session:
    for _ in range(5):
        # rotates to a new proxy before each request; tries up to 10 proxies on errors
        r = session.get("https://ipecho.net/plain", timeout=5)
        print(r.text)        # the address of the proxy
```

Proxies are scraped from several public lists (free-proxy-list.net,
socks-proxy.net, sslproxies.org, proxydb, proxynova, …). Because they're free
they come and go — `validate=True` and the built-in retry handle the churn.

## 4. Tor

```python
from anon_requests import RotatingTorSession

# Defaults: SOCKS 9050, control 9051. If a Tor process is already listening
# there, it's reused; otherwise one is launched and torn down with the session.
with RotatingTorSession(proxy_port=9050, ctrl_port=9051,
                        password="MYSUPERSAFEPSWD") as session:
    for _ in range(5):
        print(session.get("https://ipecho.net/plain").text)   # new circuit each call
```

## 5. Pin a single identity

```python
from anon_requests import ProxySession, TorSession

with ProxySession(proxy_type="https") as s:    # one proxy for the whole session
    print(s.current_proxy)
    s.get(url)

with TorSession() as s:                          # one Tor circuit
    s.get(url)
```

## 6. The composability hook

`BaseSession` builds its inner `requests.Session` from a `session_factory`
(default `requests.Session`). Pass any `requests.Session` subclass to layer
another capability **under** the rotation — e.g. an anti-bot transport that
beats Cloudflare:

```python
from anon_requests import RotatingProxySession
from unblock_requests import CloudflareSession    # separate package

session = RotatingProxySession(
    session_factory=lambda: CloudflareSession(flaresolverr_url="http://host:8191"),
)
session.get(url)   # rotates IP AND clears Cloudflare through that IP
```

See [composition.md](composition.md).

## Where next

- [api.md](api.md) — every session class, kwarg, enum and method
- [proxies.md](proxies.md) — sources, validation, rotation, proxy types/anonymity
- [tor.md](tor.md) — Tor setup, ports, circuits, requirements
- [composition.md](composition.md) — the `session_factory` hook in depth
- [advanced.md](advanced.md) — custom proxy providers, retries, gotchas
