# Composition — the `session_factory` hook

`anon_requests` owns *who you appear to be* (IP rotation). It does **not** try to
beat bot-detection (TLS fingerprinting, Cloudflare JS challenges). Those are a
separate concern — and you can layer one underneath rotation via the
`session_factory`.

## The hook

`BaseSession` (and every session that extends it) builds its inner transport
from a factory:

```python
BaseSession(session_factory: Callable[[], requests.Session] = requests.Session)
```

`refresh_session()` calls `self.session = session_factory()` and *then* applies
the proxy / Tor / header identity. So whatever `requests.Session` (or subclass)
the factory returns becomes the actual transport — with rotation layered on top.

```python
from anon_requests import RotatingProxySession

# default: a plain requests.Session
session = RotatingProxySession()

# inject any requests.Session subclass instead
session = RotatingProxySession(session_factory=lambda: MyCustomSession())
```

## Rotation + Cloudflare bypass

Pair it with [`unblock_requests`](https://github.com/LeMetadatarr/unblock_requests),
whose `CloudflareSession` **is** a `requests.Session`:

```python
from anon_requests import RotatingProxySession
from unblock_requests import CloudflareSession

session = RotatingProxySession(
    proxy_type="socks5",
    session_factory=lambda: CloudflareSession(
        flaresolverr_url="http://192.168.1.116:8191"),
)
session.get("https://www.progarchives.com/artist.asp?id=1")
```

Each request now: picks a fresh proxy → binds it to the inner
`CloudflareSession` → that session solves the Cloudflare challenge **through that
proxy** (the rotated proxy is forwarded into FlareSolverr's browser). Rotation
and bypass, end to end, no glue code.

## Why a factory instead of subclassing

`anon_requests` rotation and an anti-bot transport both want to intercept
requests. Two classes that override the same method can't be merged by
inheritance. Keeping `anon_requests` a **wrapper** that delegates to a
**pluggable inner Session** sidesteps the clash: one layer decides *when to
change identity*, the other decides *how to fetch*. Either is useful alone; the
factory lets you stack them.

## Writing your own inner transport

Anything callable returning a `requests.Session` works — add retries, caching
(`requests_cache`), custom headers, your own adapters:

```python
import requests
def factory() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = "my-bot/1.0"
    return s

session = RotatingProxySession(session_factory=factory)
```
