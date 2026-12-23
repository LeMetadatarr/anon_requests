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

Each request picks a proxy and gives it to the inner `CloudflareSession`. From
`unblock_requests` 0.4.2a1, its Wayback Machine requests use that proxy too, and
its browserless mode raises `ProxyError`, because it cannot use a proxy. Earlier
releases can send these requests directly.

## What the proxy check covers

A proxy or Tor session raises `ProxyRequired` in place of a request without a
proxy. The session cannot be pickled or copied.

A SOCKS URL that a proxy mapping has for only one of `http` and `https` serves
both. An HTTP proxy URL serves only the scheme that it has in the mapping.

The check has these limits:

- A factory whose sessions have their own `request()` method must use the
  proxies that the method gets. `anon_requests` gives them, but cannot make the
  transport use them. Such a transport raises `ProxyRequired` when `NO_PROXY` is
  set.
- The proxy lists are downloaded directly, so the list sites see your address.

## Why a factory instead of subclassing

`anon_requests` rotation and an anti-bot transport both want to intercept
requests. Two classes that override the same method can't be merged by
inheritance. Keeping `anon_requests` a **wrapper** that delegates to a
**pluggable inner Session** sidesteps the clash: one layer decides *when to
change identity*, the other decides *how to fetch*. Either is useful alone; the
factory lets you stack them.

## Writing your own inner transport

Anything callable returning a `requests.Session` works. Add retries, caching
(`requests_cache`), custom headers, your own adapters:

```python
import requests
def factory() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = "my-bot/1.0"
    return s

session = RotatingProxySession(session_factory=factory)
```
