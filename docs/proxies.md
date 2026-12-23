# Proxies
<!-- agent-hint
covers: ProxySession, RotatingProxySession, filters, proxy URL rules, custom providers, validation, errors
source: anon_requests/proxy.py, anon_requests/guard.py, anon_requests/proxy_sources/__init__.py, anon_requests/exceptions.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: composition.md
-->

A `ProxySession` keeps one proxy. A `RotatingProxySession` changes the proxy before each request. This page tells how to choose proxies and what fails.

## A request without a usable proxy

This example sends nothing. The list holds only an HTTP proxy for `http`, so an `https` request has no proxy.

```python
from anon_requests import ProxyRequired, ProxySession
from anon_requests.proxy_sources import ProxyGetter


class HttpOnly(ProxyGetter):
    def scrap_proxy_list(self):
        return [{"urls": {"http": "http://192.0.2.1:8080"}}]


with ProxySession(proxy_provider=HttpOnly()) as session:
    print(session.current_proxy)
    try:
        session.get("https://example.com/")
    except ProxyRequired as error:
        print(error)
```

```text
{'http': 'http://192.0.2.1:8080'}
no valid proxy for https://example.com/: nothing was sent
```

## Sessions

Both sessions have `get`, `post`, `put`, `patch`, `delete`, `head`, `options`, `request`, `close`, `headers`, `cookies` and `with`. They wrap a `requests.Session` and are not subclasses of it.

| Argument | Meaning |
| :--- | :--- |
| `proxy_provider` | Source of proxies. The default is `ProxyLeech`, which reads public lists |
| `proxy_type` | `ProxyType.HTTP`, `HTTPS`, `SOCKS4`, `SOCKS5` or `ANY` |
| `proxy_anonymity` | `ProxyAnonymity.TRANSPARENT`, `ANONYMOUS`, `DISTORTING`, `ELITE` or `ANY` |
| `country_codes` | Two-letter codes. Each change of proxy picks one at random. Another value raises `ValueError` |
| `validate` | Test each proxy before use, with a request to `http://ipecho.net/plain` and a time limit of 5 seconds |
| `ignore_bad` | `True` (default) drops the proxies that failed the test. With `False` they are the last choice |
| `session_factory` | Builds the inner session, see [Your own transport](composition.md) |
| `local_dns` | `True` resolves host names on this machine for SOCKS proxies |
| `max_tries` | `RotatingProxySession` only: the number of proxies to try for one request. The default is 10 |

A `TRANSPARENT` proxy sends your address to the site, and the default `ANY` includes such proxies. `ELITE` also hides that a proxy is used.

Proxies that passed `validate` are used first. A dead proxy of a `ProxySession` raises. The session does not go direct, and keeps that proxy until `rotate_identity()`.

A session that uses the public lists with validation:

```py
from anon_requests import ProxyType, RotatingProxySession

with RotatingProxySession(proxy_type=ProxyType.SOCKS5, validate=True) as session:
    session.get("https://example.com/", timeout=5)
```

More scripts are in [examples/](../examples).

`current_proxy` is the proxy mapping of the session. `set_proxy(mapping)` sets one, and `rotate_identity()` takes the next one. The session sets no headers of its own. A change of proxy keeps the headers and the cookies.

## Proxy URLs

A proxy value is a URL with a host and a port. A value without a scheme is an HTTP proxy. The schemes are `http`, `https`, `socks4`, `socks4a`, `socks5` and `socks5h`.

- An entry with a SOCKS URL for only one of `http` and `https` uses that URL for both.
- An HTTP proxy URL serves only the scheme that it has in the entry.
- Without `local_dns=True`, `socks5` becomes `socks5h` and `socks4` becomes `socks4a`, so the proxy resolves host names. With `local_dns=True`, your DNS server sees the host names.

## Retries

A `RotatingProxySession` request that raises goes to the next proxy, at most `max_tries` times. Then it raises `NoMoreProxies`. A `POST` can reach the server more than one time in this way. A response with any status is returned. When all proxies were used, the session uses them again.

Give each request a `timeout`, because each try can wait that long.

## Your own list

Subclass `ProxyGetter` and return a list from `scrap_proxy_list`. Each entry has `urls`, a mapping from `http` and `https` to proxy URLs. The filters read the keys `proxy_type`, `proxy_anonymity` and `country_code`. An entry without a valid URL is dropped with a warning.

`ProxyLeech(proxy_type=ProxyType.SOCKS5).get_proxy_list()` gives the SOCKS5 entries of the public lists without a session.

## Public lists

`ProxyLeech` reads these sources at the same time: free-proxy-list.net, socks-proxy.net, sslproxies.org, us-proxy.org, hidemy.name, proxydb.net, proxynova.com, spys.me, spys.one, sshocean.com, my-proxy.com, pubproxy.com, proxyscrape.com, geonode.com and lists on GitHub. A source that fails gives no entry. The lists are downloaded directly, so the list sites see your address. Public proxies often fail.

## Errors

| Error | Meaning |
| :--- | :--- |
| `ProxyRequired` | A request had no valid proxy, so it was not sent. It is a subclass of `requests.exceptions.ProxyError` |
| `NoMoreProxies` | No proxy matches the filters, or `max_tries` proxies failed. It is a subclass of `StopIteration` |

A proxy session cannot be pickled or copied. It does not read the `HTTP_PROXY` variables.

---
[← Prev](index.md) · [Home](index.md) · [Next →](tor.md)
