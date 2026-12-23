"""Fail closed: no request of a proxy session goes out without a proxy."""
from __future__ import annotations

from typing import Mapping
from urllib.parse import urlsplit

import requests
from requests.utils import getproxies, select_proxy

from anon_requests.exceptions import ProxyRequired

#: Schemes that make the client resolve host names, and the ones that do not.
_REMOTE_DNS = {"socks5": "socks5h", "socks4": "socks4a"}
_SCHEMES = {"http", "https", "socks4", "socks4a", "socks5", "socks5h"}


def proxy_url(value: object, local_dns: bool = False) -> str | None:
    """*value* as a usable proxy URL, or ``None``.

    A value without a scheme is an HTTP proxy. ``socks5`` and ``socks4``
    become ``socks5h`` and ``socks4a`` unless *local_dns* is true.
    """
    if not isinstance(value, str) or not value or value != value.strip():
        return None
    scheme, sep, rest = value.partition("://")
    if not sep:
        scheme, rest = "http", value
    scheme = scheme.lower()
    if scheme not in _SCHEMES:
        return None
    try:
        parts = urlsplit(f"{scheme}://{rest}")
        if not parts.hostname or not parts.port:
            return None
    except ValueError:
        return None
    if not local_dns:
        scheme = _REMOTE_DNS.get(scheme, scheme)
    return f"{scheme}://{rest}"


def proxy_urls(urls: Mapping | None, local_dns: bool = False) -> dict:
    """The valid entries of a proxy mapping. A SOCKS proxy carries any TCP, so a
    SOCKS URL for one of ``http`` and ``https`` also serves the other."""
    clean = {key: proxy_url(value, local_dns) for key, value in (urls or {}).items()}
    clean = {key: value for key, value in clean.items() if value}
    for key, other in (("http", "https"), ("https", "http")):
        if clean.get(key, "").startswith("socks"):
            clean.setdefault(other, clean[key])
    return clean


def _require(urls: Mapping | None, url: str, local_dns: bool) -> dict:
    clean = proxy_urls(urls, local_dns)
    if not select_proxy(url, clean):
        raise ProxyRequired(f"no valid proxy for {url}: nothing was sent")
    return clean


class _ProxyOnlyAdapter:
    """Every hop of a request, redirects included, passes through ``send``."""

    def __init__(self, adapter, local_dns: bool) -> None:
        self._adapter = adapter
        self._local_dns = local_dns

    def send(self, request, **kwargs):
        kwargs["proxies"] = _require(kwargs.get("proxies"), request.url, self._local_dns)
        return self._adapter.send(request, **kwargs)


def guard(session, local_dns: bool = False) -> None:
    """Make *session* refuse to send a request without a proxy."""
    if getattr(session, "_anon_guarded", False):
        return
    session._anon_guarded = True

    def refuse(*args):
        raise TypeError("a proxy session cannot be pickled or copied: "
                        "the copy would send without a proxy")

    session.__reduce_ex__ = refuse  # pickle, copy and deepcopy all ask for it
    session.trust_env = False  # HTTP_PROXY and NO_PROXY must not change the route
    adapters = isinstance(session, requests.Session)
    if adapters:
        get_adapter = session.get_adapter
        session.get_adapter = lambda url: _ProxyOnlyAdapter(get_adapter(url=url), local_dns)
    # a transport with its own request() does not use the adapters
    own_transport = not adapters or type(session).request is not requests.Session.request
    request = session.request

    def guarded(method, url, *args, **kwargs):
        if own_transport and getproxies().get("no"):
            # libcurl reads NO_PROXY even when a proxy is given
            raise ProxyRequired("NO_PROXY is set and this transport may obey it")
        kwargs["proxies"] = _require(
            {**session.proxies, **(kwargs.get("proxies") or {})}, url, local_dns)
        return request(method, url, *args, **kwargs)

    session.request = guarded
