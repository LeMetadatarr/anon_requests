# Advanced

## Custom proxy providers

`ProxySession`/`RotatingProxySession` accept any `proxy_provider` implementing
the `ProxyGetter` interface (the default is `ProxyLeech`). Subclass it to scrape
a source the library doesn't cover, or to serve proxies from your own pool/API:

```python
from anon_requests.proxy_sources import ProxyGetter   # base
from anon_requests import RotatingProxySession

class MyProxies(ProxyGetter):
    def scrap_proxy_list(self) -> list[dict]:
        # return [{"urls": {"http": "...", "https": "..."}, "country_code": "US", ...}, ...]
        ...

session = RotatingProxySession(proxy_provider=MyProxies())
```

`ProxyGetter` provides `validate()`, `remove_bad_proxies()`, `get(**filters)`
and `used_proxies` bookkeeping on top of your `scrap_proxy_list()`.

## Retry / exhaustion behaviour

`RotatingProxySession` rotates before each request. When a request raises, it
tries the next proxy, at most `max_tries` times (default 10), and then raises
`NoMoreProxies`. A response with any status is returned. Once all proxies are
used it starts reusing them.

- always pass `timeout=`, because each try can wait that long;
- prefer `validate=True` for latency-sensitive runs (pay the cost once, up front).

## Caching

`requests_cache` is a dependency; you can make the inner transport a cached
session via the factory:

```python
import requests_cache
from anon_requests import RotatingProxySession
session = RotatingProxySession(
    session_factory=lambda: requests_cache.CachedSession("anon_cache", expire_after=3600),
)
```

## Resource lifecycle

Always use the context manager (or call `.close()`):

```python
with RotatingTorSession(password="...") as s:
    ...
# Tor process launched by the session is terminated here
```

A `TorSession` that **launched** its own Tor owns it and tears it down; an
externally-running Tor is left alone.

## Gotchas

- **Free proxies are flaky.** Expect failures; lean on `validate=True` + retry.
- **Tor exits are blocklisted** on many sites — compose with an anti-bot
  transport ([composition.md](composition.md)) when you also hit Cloudflare.
- **`current_proxy`** reflects the proxy currently bound to the inner session;
  on a `RotatingProxySession` it changes every request.
- SOCKS support needs `PySocks`, a dependency. Tor control needs `stem`, which
  the `tor` extra installs.

## See also

- [proxies.md](proxies.md) · [tor.md](tor.md) · [composition.md](composition.md)
- `examples/` — runnable scripts for each pattern.
