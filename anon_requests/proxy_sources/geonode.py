"""geonode.com free proxy-list JSON API scraper.

Records carry protocol, anonymityLevel and ISO-2 country, so all fields are
populated. Each record is parsed behind a try/except so a malformed entry is
skipped instead of aborting the batch.
"""
from __future__ import annotations

import re

from anon_requests.proxy_sources import ProxyAnonymity, ProxyGetter, ProxyType

_IPV4 = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$")

_ANON = {
    "elite": ProxyAnonymity.ELITE,
    "anonymous": ProxyAnonymity.ANONYMOUS,
    "transparent": ProxyAnonymity.TRANSPARENT,
}

_TYPE = {
    "http": ProxyType.HTTP,
    "https": ProxyType.HTTPS,
    "socks4": ProxyType.SOCKS4,
    "socks5": ProxyType.SOCKS5,
}


class Geonode(ProxyGetter):
    url = (
        "https://proxylist.geonode.com/api/proxy-list"
        "?limit=500&page=1&sort_by=lastChecked&sort_type=desc"
    )

    def scrap_proxy_list(self):
        proxies = []
        data = self.session.get(self.url, headers=self.headers).json()
        for p in data.get("data", []):
            try:
                ip = str(p["ip"]).strip()
                port = str(p["port"]).strip()
                if not _IPV4.match(ip) or not port.isdigit():
                    continue
                protocols = p.get("protocols") or ["http"]
                proto = str(protocols[0]).lower()
                proxy_type = _TYPE.get(proto, ProxyType.HTTP)
                anon = _ANON.get(
                    str(p.get("anonymityLevel", "")).lower(),
                    ProxyAnonymity.ANY,
                )
                cc = p.get("country")
                cc = cc.upper() if cc else None
                if proxy_type in (ProxyType.SOCKS4, ProxyType.SOCKS5):
                    target = f"{proxy_type.value}://{ip}:{port}"
                    urls = {"http": target, "https": target}
                else:
                    urls = {"http": f"{ip}:{port}", "https": f"{ip}:{port}"}
                proxies.append({
                    "ip": ip,
                    "port": port,
                    "country_code": cc,
                    "proxy_anonymity": anon,
                    "proxy_type": proxy_type,
                    "urls": urls,
                    "last_checked": p.get("lastChecked"),
                })
            except Exception:
                continue
        return proxies
