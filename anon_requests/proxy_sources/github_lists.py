"""GitHub-hosted community proxy aggregator lists.

These are raw text/JSON files refreshed by various scrapers. They carry no
anonymity metadata for the plain-text variants (so ``proxy_anonymity`` is
``ANY``); the JSON variants (proxifly, monosans) add geo/protocol/anonymity.

Every record is parsed behind a try/except and validated (IPv4 + numeric port)
so a junk line — e.g. a stray ``error code: 502`` banner some mirrors prepend —
is skipped rather than crashing the source.
"""
from __future__ import annotations

import re

from anon_requests.proxy_sources import ProxyAnonymity, ProxyGetter, ProxyType

_IPV4 = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$")
_IPPORT = re.compile(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}):(\d{1,5})")

_ANON = {
    "elite": ProxyAnonymity.ELITE,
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


class _GithubTextList(ProxyGetter):
    """Base for ``ip:port`` (one per line) raw text lists.

    ``proxy_type`` here is the *protocol* the list represents, set per subclass.
    Lines may carry trailing ``:Country`` or a ``scheme://`` prefix — both are
    tolerated by extracting the first ``ip:port`` pair via regex.
    """

    list_type = ProxyType.HTTP

    def scrap_proxy_list(self):
        proxies = []
        page = self.session.get(self.url, headers=self.headers)
        for line in page.text.splitlines():
            try:
                line = line.strip()
                if not line:
                    continue
                m = _IPPORT.search(line)
                if not m:
                    continue
                ip, port = m.group(1), m.group(2)
                if not _IPV4.match(ip) or not port.isdigit():
                    continue
                proxies.append({
                    "ip": ip,
                    "port": port,
                    "country_code": None,
                    "proxy_anonymity": ProxyAnonymity.ANY,
                    "proxy_type": self.list_type,
                    "urls": _urls(ip, port, self.list_type),
                })
            except Exception:
                continue
        # de-duplicate
        seen, unique = set(), []
        for p in proxies:
            key = (p["ip"], p["port"])
            if key not in seen:
                seen.add(key)
                unique.append(p)
        return unique


# --- TheSpeedX/PROXY-List -------------------------------------------------
class SpeedXHTTP(_GithubTextList):
    list_type = ProxyType.HTTP
    url = "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt"


class SpeedXSOCKS4(_GithubTextList):
    list_type = ProxyType.SOCKS4
    url = "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks4.txt"


class SpeedXSOCKS5(_GithubTextList):
    list_type = ProxyType.SOCKS5
    url = "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks5.txt"


# --- monosans/proxy-list (text) ------------------------------------------
class MonosansHTTP(_GithubTextList):
    list_type = ProxyType.HTTP
    url = "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt"


class MonosansSOCKS5(_GithubTextList):
    list_type = ProxyType.SOCKS5
    url = "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt"


# --- jetkai/proxy-list (text variants of its JSON) -----------------------
class HookzofSOCKS5(_GithubTextList):
    list_type = ProxyType.SOCKS5
    url = "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt"


# --- roosterkid/openproxylist --------------------------------------------
class RoosterkidHTTPS(_GithubTextList):
    list_type = ProxyType.HTTPS
    url = "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt"


class RoosterkidSOCKS4(_GithubTextList):
    list_type = ProxyType.SOCKS4
    url = "https://raw.githubusercontent.com/roosterkid/openproxylist/main/SOCKS4_RAW.txt"


class RoosterkidSOCKS5(_GithubTextList):
    list_type = ProxyType.SOCKS5
    url = "https://raw.githubusercontent.com/roosterkid/openproxylist/main/SOCKS5_RAW.txt"


# --- sunny9577/proxy-scraper ---------------------------------------------
class SunnyHTTP(_GithubTextList):
    list_type = ProxyType.HTTP
    url = "https://raw.githubusercontent.com/sunny9577/proxy-scraper/master/proxies.txt"


# --- zloi-user/hideip.me (ip:port:Country) -------------------------------
class HideIpMeHTTP(_GithubTextList):
    list_type = ProxyType.HTTP
    url = "https://raw.githubusercontent.com/zloi-user/hideip.me/main/http.txt"


class HideIpMeHTTPS(_GithubTextList):
    list_type = ProxyType.HTTPS
    url = "https://raw.githubusercontent.com/zloi-user/hideip.me/main/https.txt"


class HideIpMeSOCKS4(_GithubTextList):
    list_type = ProxyType.SOCKS4
    url = "https://raw.githubusercontent.com/zloi-user/hideip.me/main/socks4.txt"


class HideIpMeSOCKS5(_GithubTextList):
    list_type = ProxyType.SOCKS5
    url = "https://raw.githubusercontent.com/zloi-user/hideip.me/main/socks5.txt"


# --- proxifly/free-proxy-list (JSON, has geo + anonymity) ----------------
class Proxifly(ProxyGetter):
    url = "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/all/data.json"

    def scrap_proxy_list(self):
        proxies = []
        data = self.session.get(self.url, headers=self.headers).json()
        for p in data:
            try:
                ip = str(p["ip"]).strip()
                port = str(p["port"]).strip()
                if not _IPV4.match(ip) or not port.isdigit():
                    continue
                proxy_type = _TYPE.get(
                    str(p.get("protocol", "http")).lower(), ProxyType.HTTP
                )
                anon = _ANON.get(
                    str(p.get("anonymity", "")).lower(), ProxyAnonymity.ANY
                )
                geo = p.get("geolocation") or {}
                cc = geo.get("country")
                cc = cc.upper() if cc and cc != "ZZ" else None
                proxies.append({
                    "ip": ip,
                    "port": port,
                    "country_code": cc,
                    "proxy_anonymity": anon,
                    "proxy_type": proxy_type,
                    "urls": _urls(ip, port, proxy_type),
                })
            except Exception:
                continue
        return proxies


# --- jetkai/proxy-list (JSON: {http,https,socks4,socks5: [ip:port,...]}) --
class Jetkai(ProxyGetter):
    url = "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/json/proxies.json"

    def scrap_proxy_list(self):
        proxies = []
        data = self.session.get(self.url, headers=self.headers).json()
        for proto, entries in data.items():
            proxy_type = _TYPE.get(str(proto).lower())
            if proxy_type is None or not isinstance(entries, list):
                continue
            for entry in entries:
                try:
                    m = _IPPORT.search(str(entry))
                    if not m:
                        continue
                    ip, port = m.group(1), m.group(2)
                    if not _IPV4.match(ip) or not port.isdigit():
                        continue
                    proxies.append({
                        "ip": ip,
                        "port": port,
                        "country_code": None,
                        "proxy_anonymity": ProxyAnonymity.ANY,
                        "proxy_type": proxy_type,
                        "urls": _urls(ip, port, proxy_type),
                    })
                except Exception:
                    continue
        # de-duplicate (http/https lists overlap)
        seen, unique = set(), []
        for p in proxies:
            key = (p["ip"], p["port"], p["proxy_type"])
            if key not in seen:
                seen.add(key)
                unique.append(p)
        return unique


# --- monosans/proxy-list (JSON, has geo + protocol) ----------------------
class MonosansJSON(ProxyGetter):
    url = "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies.json"

    def scrap_proxy_list(self):
        proxies = []
        data = self.session.get(self.url, headers=self.headers).json()
        for p in data:
            try:
                ip = str(p["host"]).strip()
                port = str(p["port"]).strip()
                if not _IPV4.match(ip) or not port.isdigit():
                    continue
                proxy_type = _TYPE.get(
                    str(p.get("protocol", "http")).lower(), ProxyType.HTTP
                )
                cc = None
                try:
                    cc = (p["geolocation"]["country"]["iso_code"]).upper()
                except Exception:
                    cc = None
                proxies.append({
                    "ip": ip,
                    "port": port,
                    "country_code": cc,
                    "proxy_anonymity": ProxyAnonymity.ANY,
                    "proxy_type": proxy_type,
                    "urls": _urls(ip, port, proxy_type),
                })
            except Exception:
                continue
        return proxies
