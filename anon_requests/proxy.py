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
        self.country_codes = country_codes or []
        if validate:
            self.proxy_provider.validate()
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
    """A :class:`ProxySession` that rotates the proxy before every request."""

    def rotate(self) -> None:
        """Advance to the next proxy, recycling used ones when exhausted."""
        try:
            self.rotate_identity()
        except NoMoreProxies:
            if len(self.proxy_provider.used_proxies) == 0:
                raise  # no proxies scrapped at all
            # reset used proxy list
            self.proxy_provider.used_proxies = []
        self.rotate_identity()

    def get(self, *args: Any, **kwargs: Any) -> requests.Response:
        while True:
            try:
                self.rotate()
                return self.session.get(*args, **kwargs)
            except Exception:
                # next proxy
                pass

    def post(self, *args: Any, **kwargs: Any) -> requests.Response:
        while True:
            try:
                self.rotate()
                return self.session.post(*args, **kwargs)
            except Exception:
                # next proxy
                pass

    def put(self, *args: Any, **kwargs: Any) -> requests.Response:
        while True:
            try:
                self.rotate()
                return self.session.put(*args, **kwargs)
            except Exception:
                # next proxy
                pass

    def patch(self, *args: Any, **kwargs: Any) -> requests.Response:
        while True:
            try:
                self.rotate()
                return self.session.patch(*args, **kwargs)
            except Exception:
                # next proxy
                pass

    def delete(self, *args: Any, **kwargs: Any) -> requests.Response:
        while True:
            try:
                self.rotate()
                return self.session.delete(*args, **kwargs)
            except Exception:
                # next proxy
                pass
