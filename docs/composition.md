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

The `CloudflareSession` class of [unblock_requests](https://github.com/LeMetadatarr/unblock_requests) is a `requests.Session`, so `session_factory=lambda: CloudflareSession()` works. Install that package too.

## What the proxy check covers

A proxy or Tor session raises `ProxyRequired` in place of a request without a proxy, also on a redirect. A factory whose sessions have their own `request()` method must use the proxies that the method gets. `anon_requests` gives them, but cannot make the transport use them. Such a transport raises `ProxyRequired` when `NO_PROXY` is set.

---
[← Prev](tor.md) · [Home](index.md)
