# API reference

All names are re-exported from the top-level `anon_requests` package.

## Sessions

Every session wraps a `requests.Session` and exposes `.get/.post/.put/.patch/
.delete/.head/.options/.request`, `headers`, `cookies`, plus context-manager use (`with ... as session:`). They are **not**
subclasses of `requests.Session` — they delegate to an inner one (see
`session_factory`).

### `RotatingProxySession` / `ProxySession`

```python
ProxySession(
    proxy_provider: ProxyGetter | None = None,
    proxy_type: ProxyType = ProxyType.ANY,
    proxy_anonymity: ProxyAnonymity = ProxyAnonymity.ANY,
    country_codes: list[str] | None = None,
    validate: bool = False,
    ignore_bad: bool = True,
    session_factory: Callable[[], requests.Session] = requests.Session,
    local_dns: bool = False,
)
```

| Kwarg | Meaning |
|---|---|
| `proxy_provider` | Source of proxies; defaults to `ProxyLeech` (scrapes public lists). |
| `proxy_type` | `ProxyType` — `HTTP`/`HTTPS`/`SOCKS4`/`SOCKS5`/`ANY`. |
| `proxy_anonymity` | `ProxyAnonymity` — `TRANSPARENT`/`ANONYMOUS`/`ELITE`/`ANY`. |
| `country_codes` | Restrict to these two-letter country codes, one picked at random per rotation. Another value raises `ValueError`. |
| `validate` | Test each proxy before use (slower, more reliable). |
| `ignore_bad` | Drop proxies that failed validation. With `False` they are the last choice. |
| `local_dns` | Resolve host names on this machine for SOCKS proxies. |
| `max_tries` | `RotatingProxySession` only: proxies to try for one request (default 10). |
| `session_factory` | Builds the inner `requests.Session` — inject a subclass here. |

- `ProxySession` picks one proxy at construction and keeps it.
- `RotatingProxySession` overrides `.get/.post/...` to **rotate before every
  request** and goes to the next proxy when a request raises. It raises
  `NoMoreProxies` after `max_tries` proxies, or when none matches the filters.

Properties / methods: `current_proxy` (the bound proxy mapping),
`set_proxy(mapping)`, `rotate_identity()`, `rotate()` (on the rotating variant).

### `RotatingTorSession` / `TorSession`

```python
TorSession(
    proxy_port: int = 9050,
    ctrl_port: int = 9051,
    password: str | None = None,
    session_factory: Callable[[], requests.Session] = requests.Session,
    local_dns: bool = False,
)
```

These classes need the `tor` extra (`pip install 'anon_requests[tor]'`), and
raise `ImportError` without it. Routes through Tor's SOCKS proxy. If no Tor process is listening on the given
ports, one is launched and owned by the session (closed on exit). `password` is
the Tor control-port password. `RotatingTorSession` requests a **new circuit
before every request**; `TorSession` keeps one circuit.

## Enums

```python
from anon_requests import ProxyType, ProxyAnonymity
```

- `ProxyType`: `HTTP`, `HTTPS`, `SOCKS4`, `SOCKS5`, `ANY` (string-valued, so
  `proxy_type="socks5"` also works).
- `ProxyAnonymity`: `TRANSPARENT`, `ANONYMOUS`, `ELITE`, `ANY`.

## Proxy provider

### `ProxyLeech`
The default `ProxyGetter`: concurrently scrapes the public proxy lists, with
`.validate()`, `.remove_bad_proxies()`, `.get(**filters)`, and `used_proxies`
bookkeeping. Subclass `ProxyGetter` to supply your own source — see
[advanced.md](advanced.md).

## Exceptions

- `NoMoreProxies` — no proxy matches the filters, or `max_tries` proxies failed.
  The message says how many entries each filter left.
- `ProxyRequired` — a request had no valid proxy, so it was not sent.

## `BaseSession` (composition base)

```python
BaseSession(session_factory: Callable[[], requests.Session] = requests.Session)
```

Builds `self.session = session_factory()` in `refresh_session()` and applies
identity (proxy/Tor/headers) afterward. Override points: `refresh_session`,
`rotate_identity`, `close`. The `session_factory` is how you inject a different
transport — see [composition.md](composition.md).

## Exports

```python
from anon_requests import (
    ProxySession, RotatingProxySession,
    TorSession, RotatingTorSession,
    ProxyType, ProxyAnonymity, ProxyLeech,
    NoMoreProxies, ProxyRequired,
)
```
