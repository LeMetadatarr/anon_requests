from __future__ import annotations

import concurrent.futures
import random
from typing import Any, Callable

import requests

from anon_requests.base_session import BaseSession
from anon_requests.exceptions import NoMoreProxies, ProxyRequired
from anon_requests.guard import guard, proxy_urls
from anon_requests.proxy_sources import ProxyGetter, ProxyType, ProxyAnonymity
from anon_requests.proxy_sources.free_proxy_list import (
    SSLProxies,
    SocksProxy,
    FreeProxyList,
    UKProxy,
    USProxy,
    AnonProxies,
)
from anon_requests.proxy_sources.hidemyname import HideMyName
from anon_requests.proxy_sources.my_proxy import MyProxy
from anon_requests.proxy_sources.proxydb import ProxyDB
from anon_requests.proxy_sources.proxynova import ProxyNova
from anon_requests.proxy_sources.pubproxy import PubProxy
from anon_requests.proxy_sources.spysme import SpysMe
from anon_requests.proxy_sources.spysone import SpysOne
from anon_requests.proxy_sources.ssh_ocean import SSHOcean
from anon_requests.proxy_sources.proxyscrape import (
    ProxyScrapeHTTP,
    ProxyScrapeSOCKS4,
    ProxyScrapeSOCKS5,
)
from anon_requests.proxy_sources.geonode import Geonode
from anon_requests.proxy_sources.github_lists import (
    SpeedXHTTP,
    SpeedXSOCKS4,
    SpeedXSOCKS5,
    MonosansHTTP,
    MonosansSOCKS5,
    MonosansJSON,
    HookzofSOCKS5,
    RoosterkidHTTPS,
    RoosterkidSOCKS4,
    RoosterkidSOCKS5,
    SunnyHTTP,
    HideIpMeHTTP,
    HideIpMeHTTPS,
    HideIpMeSOCKS4,
    HideIpMeSOCKS5,
    Proxifly,
    Jetkai,
)


class ProxyLeech(ProxyGetter):
    """Aggregate proxies scrapped concurrently from every known source.

    Each source is constructed and scrapped inside a worker behind a
    try/except, so one broken or changed site (a dead source, altered markup,
    a network error) yields zero proxies from that source instead of taking
    down the whole leech. The library stays functional as long as *any* source
    works.
    """

    # Construct sources lazily inside the workers — instantiating a source
    # scrapes it (ProxyGetter.__init__), so building this list eagerly would
    # scrape everything serially and let one failure abort construction.
    SOURCE_CLASSES = [
        SSLProxies, HideMyName, SSHOcean, ProxyDB, PubProxy, MyProxy,
        SpysMe, FreeProxyList, SocksProxy, USProxy, UKProxy, AnonProxies,
        SpysOne, ProxyNova,
        # JSON / text APIs
        ProxyScrapeHTTP, ProxyScrapeSOCKS4, ProxyScrapeSOCKS5, Geonode,
        # GitHub community aggregator lists
        SpeedXHTTP, SpeedXSOCKS4, SpeedXSOCKS5,
        MonosansHTTP, MonosansSOCKS5, MonosansJSON,
        HookzofSOCKS5, RoosterkidHTTPS, RoosterkidSOCKS4, RoosterkidSOCKS5,
        SunnyHTTP, HideIpMeHTTP, HideIpMeHTTPS, HideIpMeSOCKS4, HideIpMeSOCKS5,
        Proxifly, Jetkai,
    ]

    def scrap_proxy_list(self) -> list[dict]:
        proxy_list: list[dict] = []
        if self.verbose:
            print("scrapping proxies")

        def _scrap(source_cls) -> list[dict]:
            try:
                return list(source_cls().all_proxies)
            except Exception as exc:  # never let one source break the leech
                if self.verbose:
                    print(source_cls.__name__, "failed:", exc)
                return []

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=self.workers
        ) as executor:
            future_to_source = {
                executor.submit(_scrap, cls): cls for cls in self.SOURCE_CLASSES
            }
            for future in concurrent.futures.as_completed(future_to_source):
                new = future.result()  # _scrap never raises
                proxy_list += new
                if self.verbose:
                    print(
                        future_to_source[future].__name__,
                        len(new), "proxies scrapped",
                    )
        return proxy_list


class ProxySession(BaseSession):
    """A session that routes requests through a scrapped proxy."""

    def __init__(
        self,
        proxy_provider: ProxyGetter | None = None,
        proxy_type: ProxyType = ProxyType.ANY,
        proxy_anonymity: ProxyAnonymity = ProxyAnonymity.ANY,
        country_codes: list[str] | None = None,
        validate: bool = False,
        ignore_bad: bool = True,
        session_factory: Callable[[], requests.Session] = requests.Session,
        local_dns: bool = False,
    ) -> None:
        self.local_dns = local_dns
        proxy_provider = proxy_provider or ProxyLeech(
            proxy_anonymity=proxy_anonymity, proxy_type=proxy_type
        )
        self.proxy_provider = proxy_provider
        self.proxy_type = proxy_type
        self.anonymity = proxy_anonymity
        self.country_codes = [code.upper() for code in country_codes or []]
        for code in self.country_codes:
            if len(code) != 2 or not code.isalpha():
                raise ValueError(f"country_codes takes two-letter codes, not {code!r}")
        if validate:
            self.proxy_provider.validate()
        self.proxy_provider.use_bad = not ignore_bad
        if ignore_bad:
            self.proxy_provider.remove_bad_proxies()
        super().__init__(session_factory=session_factory)

    def refresh_session(self) -> None:
        """Build a fresh inner session that only sends through a proxy."""
        self.session = self._session_factory()
        guard(self.session, self.local_dns)
        self.rotate_identity()

    @property
    def current_proxy(self) -> dict:
        """The proxy mapping currently bound to the session."""
        return self.session.proxies

    def rotate_identity(self) -> None:
        """Pick a fresh proxy and bind it to the session."""
        kwargs: dict[str, Any] = {}
        if self.proxy_type != ProxyType.ANY:
            kwargs["proxy_type"] = self.proxy_type
        if self.anonymity != ProxyAnonymity.ANY:
            kwargs["proxy_anonymity"] = self.anonymity
        if self.country_codes:
            kwargs["country_code"] = random.choice(self.country_codes)
        proxy = self.proxy_provider.get(**kwargs)
        urls = proxy["urls"]
        if self.local_dns:
            urls = proxy.get("local_dns_urls", urls)
        self.set_proxy(urls)

    def set_proxy(self, proxy: dict) -> None:
        """Bind a specific proxy mapping to the session."""
        urls = proxy_urls(proxy, self.local_dns)
        if not urls:
            raise ProxyRequired(f"no valid proxy URL in {proxy!r}")
        self.session.proxies = urls


class RotatingProxySession(ProxySession):
    """A :class:`ProxySession` that rotates the proxy before every request.

    A request tries at most *max_tries* proxies and then raises
    :class:`~anon_requests.exceptions.NoMoreProxies`.
    """

    def __init__(self, *args: Any, max_tries: int = 10, **kwargs: Any) -> None:
        self.max_tries = max_tries
        super().__init__(*args, **kwargs)

    def rotate_identity(self) -> None:
        """Bind the next proxy, recycling used ones when all were used."""
        try:
            super().rotate_identity()
        except NoMoreProxies:
            if not self.proxy_provider.used_proxies:
                raise  # none matches the filters
            self.proxy_provider.used_proxies = []
            super().rotate_identity()

    def rotate(self) -> None:
        """Advance to the next proxy."""
        self.rotate_identity()

    def _send(self, method: str, *args: Any, **kwargs: Any) -> requests.Response:
        error: Exception | None = None
        for _ in range(self.max_tries):
            self.rotate()
            try:
                return getattr(self.session, method)(*args, **kwargs)
            except Exception as exc:  # a transport of its own raises its own errors
                error = exc  # next proxy
        raise NoMoreProxies(f"{self.max_tries} proxies failed") from error

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        return self._send("request", method, url, **kwargs)

    def head(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self._send("head", *args, **kwargs)

    def options(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self._send("options", *args, **kwargs)

    def get(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self._send("get", *args, **kwargs)

    def post(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self._send("post", *args, **kwargs)

    def put(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self._send("put", *args, **kwargs)

    def patch(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self._send("patch", *args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self._send("delete", *args, **kwargs)
