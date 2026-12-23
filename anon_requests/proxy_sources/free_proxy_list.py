import logging

from anon_requests.proxy_sources import ProxyGetter, ProxyAnonymity, ProxyType
import bs4

LOG = logging.getLogger(__name__)

_COLUMNS = ("ip:port", "country", "anonymity", "last checked")


def _text(cell):
    return cell.get_text(strip=True)


def _rows(doc, *columns):
    """Rows of the table that has *columns*, as header name -> cell."""
    for table in doc.find_all("table"):
        names = [th.get_text(strip=True).lower() for th in table.find_all("th")]
        if set(columns) <= set(names):
            for row in table.find_all("tr"):
                cells = row.find_all("td")
                if len(cells) == len(names):
                    yield dict(zip(names, cells))
            return


def _anonymity(text):
    text = text.lower().replace(" proxy", "")
    if text == "elite":
        return ProxyAnonymity.ELITE
    if text == "anonymous":
        return ProxyAnonymity.ANONYMOUS
    return ProxyAnonymity.TRANSPARENT


def _country_code(cell):
    """The code in the flag icon of the country cell, or ``""``."""
    flag = cell.find("span", class_="flag")
    for name in flag.get("class", []) if flag else []:
        if name.startswith("flag-") and len(name) == 7:
            return name[5:].upper()
    LOG.warning("no country code for %r", _text(cell))
    return ""


def _entry(cells, proxy_type, scheme):
    row = {name: _text(cell) for name, cell in cells.items()}
    ip, _, port = row["ip:port"].partition(":")
    urls = {}
    if ip and port.isdigit():
        url = f"{scheme}{ip}:{port}"
        urls = {"http": url, "https": url}
    return {"ip": ip,
            "port": port,
            "country_code": _country_code(cells["country"]),
            "country_name": row["country"],
            "proxy_anonymity": _anonymity(row["anonymity"]),
            "proxy_type": proxy_type,
            "urls": urls,
            "last_checked": row["last checked"]}


class FreeProxyList(ProxyGetter):
    url = 'https://free-proxy-list.net'

    def scrap_proxy_list(self):
        page = self.session.get(self.url, headers=self.headers)
        doc = bs4.BeautifulSoup(page.content, features="html.parser")
        types = {"HTTP": ProxyType.HTTP, "HTTPS": ProxyType.HTTPS}
        return [_entry(row, types[_text(row["protocol"]).upper()], "")
                for row in _rows(doc, "protocol", *_COLUMNS)
                if _text(row["protocol"]).upper() in types]


class SocksProxy(ProxyGetter):
    url = 'https://www.socks-proxy.net'

    def scrap_proxy_list(self):
        page = self.session.get(self.url, headers=self.headers)
        doc = bs4.BeautifulSoup(page.content, features="html.parser")
        types = {"SOCKS4": ProxyType.SOCKS4, "SOCKS5": ProxyType.SOCKS5}
        return [_entry(row, types[_text(row["socks version"]).upper()],
                       _text(row["socks version"]).lower() + "://")
                for row in _rows(doc, "socks version", *_COLUMNS)
                if _text(row["socks version"]).upper() in types]


class SSLProxies(FreeProxyList):
    url = 'https://www.sslproxies.org'


class UKProxy(FreeProxyList):
    url = 'https://free-proxy-list.net/uk-proxy.html'


class USProxy(FreeProxyList):
    url = 'https://www.us-proxy.org/'


class AnonProxies(FreeProxyList):
    url = 'https://free-proxy-list.net/anonymous-proxy.html'
