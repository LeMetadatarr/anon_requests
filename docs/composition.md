# Your own transport
<!-- agent-hint
covers: session_factory, the proxy check, limits
source: anon_requests/base_session.py, anon_requests/guard.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: proxies.md
-->

`session_factory` is a callable that returns a `requests.Session` or a subclass. The proxy or Tor setting is applied to that session, so a transport of your own runs under it.

## Example

```python
import requests
from anon_requests import RotatingProxySession
from anon_requests.proxy_sources import ProxyGetter


class OneProxy(ProxyGetter):
    def scrap_proxy_list(self):
        return [{"urls": {"http": "http://192.0.2.1:8080"}}]


def factory():
    session = requests.Session()
    session.headers["User-Agent"] = "my-bot/1.0"
    return session


with RotatingProxySession(proxy_provider=OneProxy(), session_factory=factory) as session:
    print(session.headers["User-Agent"])
    print(session.current_proxy)
```

```text
my-bot/1.0
{'http': 'http://192.0.2.1:8080'}
```

## unblock_requests

The `CloudflareSession` class of [unblock_requests](https://github.com/LeMetadatarr/unblock_requests) is a `requests.Session`, so `session_factory=lambda: CloudflareSession()` works. Use `unblock_requests` 1.1.2a1 or later. With an earlier release, a redirect to the other scheme can go out directly and show your address.

## What the proxy check covers

With a plain `requests.Session`, a request without a proxy raises `ProxyRequired`, also on a redirect. A session with its own `request()` method is checked for the first URL only. The rest is the work of that session. `anon_requests` gives it the proxies, but cannot make it use them. It raises `ProxyRequired` when `NO_PROXY` is set.

`CloudflareSession` raises `ProxyError` for a redirect without a proxy, from `unblock_requests` 1.1.2a1.

---
[← Prev](tor.md) · [Home](index.md)
