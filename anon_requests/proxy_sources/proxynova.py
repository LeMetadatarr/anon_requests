"""proxynova.com scraper.

ProxyNova obfuscates each IP with a per-row ``document.write(...)`` that
assembles the address from JavaScript string operations (``substring`` /
``concat`` / ``repeat`` / ``atob``) to defeat naive scrapers. We evaluate that
small, constrained expression in a sandbox (no builtins, only the string ops it
uses) and only emit rows that decode to a valid IPv4 — junk rows are skipped
rather than polluting the pool.
"""
from __future__ import annotations

import base64
import concurrent.futures
import re

import bs4

from anon_requests.proxy_sources import ProxyAnonymity, ProxyGetter, ProxyType

_IPV4 = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$")
_DOCWRITE = re.compile(r"document\.write\((.*)\)\s*;?\s*$", re.S)
_STR_LITERAL = re.compile(r'"([^"]*)"')


class _JStr(str):
    """A ``str`` with the JS methods ProxyNova's obfuscation relies on."""

    def substring(self, a, b=None):
        a = max(0, int(a))
        b = len(self) if b is None else int(b)
        if a > b:
            a, b = b, a
        return _JStr(self[a:b])

    def concat(self, *parts):
        return _JStr(str(self) + "".join(str(p) for p in parts))

    def repeat(self, n):
        return _JStr(str(self) * int(n))


def _atob(s):
    return base64.b64decode(s).decode("latin-1")


def decode_ip(script_text: str) -> str | None:
    """Evaluate a ProxyNova ``document.write(...)`` IP expression → IPv4 / None."""
    m = _DOCWRITE.search((script_text or "").strip())
    if not m:
        return None
    expr = _STR_LITERAL.sub(r'_JStr("\1")', m.group(1))
    try:
        value = str(eval(  # noqa: S307 — sandboxed: no builtins, only _JStr/atob
            expr, {"__builtins__": {}}, {"_JStr": _JStr, "atob": _atob}))
    except Exception:
        return None
    return value if _IPV4.match(value) else None


class ProxyNova(ProxyGetter):
    url = 'https://www.proxynova.com/proxy-server-list/'

    def scrap_proxy_list(self):
        urls = [self.url]
        country_list = ["us", "ca", "br", "ar", "ve", "gb", "ru", "fr",
                        "de", "pl", "ua", "cn", "hk", "jp", "tw", "kr"]
        urls += [self.url + "country-" + c for c in country_list]

        def get_url(url):
            proxies = []
            page = self.session.get(url, headers=self.headers)
            doc = bs4.BeautifulSoup(page.content, features="html.parser")
            for el in doc.find_all("tr"):
                try:
                    fields = el.find_all("td")
                    if len(fields) < 7:
                        continue
                    script = fields[0].find("script")
                    ip = decode_ip(script.string or script.text) if script else None
                    if not ip:
                        continue
                    port = fields[1].get_text(strip=True)
                    if not port.isdigit():
                        continue
                    flag = (str(fields[5]).split('class="flag flag-')[-1]
                            .split('"')[0].split(" ")[0].upper())
                    last_check = (str(fields[2]).split('datetime="')[-1]
                                  .split('"')[0])
                    texts = [e.get_text(strip=True) for e in fields]
                    anon = texts[-1].lower()
                    if anon == "elite":
                        anon = ProxyAnonymity.ELITE
                    elif anon == "anonymous":
                        anon = ProxyAnonymity.ANONYMOUS
                    else:
                        anon = ProxyAnonymity.TRANSPARENT
                    proxies.append({"ip": ip,
                                    "port": port,
                                    "country_code": flag,
                                    "country_name": texts[5].split("\n")[0],
                                    "proxy_anonymity": anon,
                                    "proxy_type": ProxyType.HTTP,
                                    "ping": texts[3],
                                    "uptime": texts[4].split("\n")[0],
                                    "urls": {"http": f"{ip}:{port}",
                                             "https": f"{ip}:{port}"},
                                    "last_checked": last_check})
                except Exception:
                    continue
            return proxies

        scrapped = []
        with concurrent.futures.ThreadPoolExecutor(
                max_workers=self.workers) as executor:
            futures = {executor.submit(get_url, u): u for u in urls}
            for future in concurrent.futures.as_completed(futures):
                try:
                    scrapped += future.result()
                except Exception:
                    continue
        # de-duplicate (the same proxy appears across country pages)
        seen, unique = set(), []
        for p in scrapped:
            key = (p["ip"], p["port"])
            if key not in seen:
                seen.add(key)
                unique.append(p)
        return unique


class ProxyNovaTransparent(ProxyNova):
    def scrap_proxy_list(self):
        return [p for p in super().scrap_proxy_list()
                if p["proxy_anonymity"] == ProxyAnonymity.TRANSPARENT]


class ProxyNovaAnonymous(ProxyNova):
    def scrap_proxy_list(self):
        return [p for p in super().scrap_proxy_list()
                if p["proxy_anonymity"] == ProxyAnonymity.ANONYMOUS]


class ProxyNovaElite(ProxyNova):
    def scrap_proxy_list(self):
        return [p for p in super().scrap_proxy_list()
                if p["proxy_anonymity"] == ProxyAnonymity.ELITE]
