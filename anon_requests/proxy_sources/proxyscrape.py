"""proxyscrape.com free-proxy API (v3) scraper.

The JSON endpoint returns rich records (anonymity, country, protocol) so it is
preferred. Each record is parsed defensively — a malformed entry is skipped
rather than aborting the batch.
"""
from __future__ import annotations

import re

from anon_requests.proxy_sources import ProxyAnonymity, ProxyGetter, ProxyType

_IPV4 = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$")

_ANON = {
    "elite": ProxyAnonymity.ELITE,
    "elite proxy": ProxyAnonymity.ELITE,
    "anonymous": ProxyAnonymity.ANONYMOUS,
    "distorting": ProxyAnonymity.DISTORTING,
    "transparent": ProxyAnonymity.TRANSPARENT,
}

_TYPE = {
    "http": ProxyType.HTTP,
    "https": ProxyType.HTTPS,
    "socks4": ProxyType.SOCKS4,
    "socks5": ProxyType.SOCKS5,
}


def _urls(ip: str, port: str, proxy_type: ProxyType) -> dict:
    if proxy_type in (ProxyType.SOCKS4, ProxyType.SOCKS5):
        target = f"{proxy_type.value}://{ip}:{port}"
        return {"http": target, "https": target}
    return {"http": f"{ip}:{port}", "https": f"{ip}:{port}"}


class ProxyScrape(ProxyGetter):
    """proxyscrape v3 JSON API (defaults to http)."""

    protocol = "http"
    url = (
        "https://api.proxyscrape.com/v3/free-proxy-list/get"
        "?request=displayproxies&proxy_format=ipport&format=json"
    )

    def scrap_proxy_list(self):
        proxies = []
        url = self.url + f"&protocol={self.protocol}"
        data = self.session.get(url, headers=self.headers).json()
        for p in data.get("proxies", []):
            try:
                ip = str(p["ip"]).strip()
                port = str(p["port"]).strip()
                if not _IPV4.match(ip) or not port.isdigit():
                    continue
                proxy_type = _TYPE.get(
                    str(p.get("protocol", self.protocol)).lower(),
                    ProxyType.HTTP,
                )
                anon = _ANON.get(
                    str(p.get("anonymity", "")).lower(), ProxyAnonymity.ANY
                )
                ip_data = p.get("ip_data") or {}
                cc = ip_data.get("countryCode")
                cc = cc.upper() if cc else None
                proxies.append({
                    "ip": ip,
                    "port": port,
                    "country_code": cc,
                    "country_name": ip_data.get("country"),
                    "proxy_anonymity": anon,
                    "proxy_type": proxy_type,
                    "urls": _urls(ip, port, proxy_type),
                })
            except Exception:
                continue
        return proxies


class ProxyScrapeHTTP(ProxyScrape):
    protocol = "http"


class ProxyScrapeSOCKS4(ProxyScrape):
    protocol = "socks4"


class ProxyScrapeSOCKS5(ProxyScrape):
    protocol = "socks5"
