# Proxies — sources, validation, rotation

## Where proxies come from

By default a `ProxySession`/`RotatingProxySession` uses `ProxyLeech`, which
concurrently scrapes many public proxy lists and merges them:

- **HTML/JS scrapers** — free-proxy-list.net, socks-proxy.net,
  sslproxies.org, proxydb, proxynova, spys.me/.one, ssh-ocean, hidemyname,
  my-proxy.com.
- **JSON / text APIs** — proxyscrape (http/socks4/socks5), geonode, pubproxy.
- **GitHub community aggregator lists** — TheSpeedX/PROXY-List,
  monosans/proxy-list (text + JSON), proxifly/free-proxy-list,
  jetkai/proxy-list, hookzof/socks5_list, roosterkid/openproxylist,
  sunny9577/proxy-scraper, zloi-user/hideip.me.

These are **free public proxies**: abundant but unreliable and short-lived.
Plan for churn. Each source parses defensively — a dead site, changed layout,
or junk line yields fewer/zero proxies from that source rather than breaking the
leech.

## Filtering

```python
from anon_requests import RotatingProxySession, ProxyType, ProxyAnonymity

session = RotatingProxySession(
    proxy_type=ProxyType.SOCKS5,            # or "socks5"
    proxy_anonymity=ProxyAnonymity.ELITE,   # hide that you're proxying at all
    country_codes=["US", "DE", "NL"],       # random pick among these per rotation
)
```

- **`proxy_type`** — `HTTP` / `HTTPS` / `SOCKS4` / `SOCKS5` / `ANY`.
  SOCKS5 needs `PySocks` (a declared dependency).
- **`proxy_anonymity`** — `TRANSPARENT` (forwards your IP), `ANONYMOUS`,
  `ELITE` (hides that a proxy is used), `ANY`.
- **`country_codes`** — restrict egress geography; one is chosen at random each
  rotation.

## Validation & churn handling

```python
# validate up front: each proxy is tested, dead ones dropped
RotatingProxySession(validate=True, ignore_bad=True)
```

- `validate=True` — test every scraped proxy before use. Slower to start, far
  fewer mid-run failures. Validated proxies are tried first.
- `ignore_bad=True` (default) — drop proxies that failed validation. Set
  `False` to also try "bad" ones once the good ones run out (and get
  `NoMoreProxies` when truly exhausted).

`RotatingProxySession` rotates **before each request** and keeps retrying with
new proxies until it gets a `200`, so transient dead proxies are mostly
invisible to you — at the cost of latency. Once every proxy has been tried it
starts reusing them.

```python
with RotatingProxySession(proxy_type=ProxyType.SOCKS5, validate=True) as s:
    for _ in range(10):
        print(s.get("https://ipecho.net/plain", timeout=5).text)
```

> Because it retries until success, a request can **hang for a while** when most
> proxies are dead. Always pass a `timeout=` and consider a wall-clock budget.

## Pinning a single proxy

```python
from anon_requests import ProxySession
with ProxySession(proxy_type="https") as s:
    print(s.current_proxy)          # the bound mapping
    s.get(url); s.get(url2)         # same proxy both times
    s.rotate_identity()             # manually pick a fresh one
    s.set_proxy({"http": "http://1.2.3.4:8080", "https": "http://1.2.3.4:8080"})
```

## Just harvesting a proxy list

`ProxyLeech` is usable on its own as a scraper (see `examples/proxy_leech.py`):

```python
from anon_requests import ProxyLeech, ProxyType
leech = ProxyLeech(proxy_type=ProxyType.SOCKS5)
proxies = leech.scrap_proxy_list()    # list of proxy dicts
```
