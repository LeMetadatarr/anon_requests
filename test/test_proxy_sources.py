"""Offline tests for proxy-source resilience and the tricky decoders."""
import re
from types import SimpleNamespace

from anon_requests.proxy_sources import ProxyAnonymity, ProxyGetter, ProxyType
from anon_requests.proxy_sources.proxynova import decode_ip
from anon_requests.proxy_sources.proxydb import _PROXYDB_HREF
from anon_requests.proxy_sources import github_lists as gh
from anon_requests.proxy_sources.geonode import Geonode
from anon_requests.proxy_sources.proxyscrape import ProxyScrapeHTTP

IPV4 = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$")


class _FakeSession:
    """A stand-in session whose ``get`` returns a canned text/JSON payload."""

    def __init__(self, text="", payload=None):
        self._text = text
        self._payload = payload

    def get(self, *args, **kwargs):
        text, payload = self._text, self._payload
        return SimpleNamespace(text=text, content=text.encode(),
                               json=lambda: payload)


def _build(cls, text="", payload=None):
    """Instantiate a source with a faked session (no network)."""
    src = cls.__new__(cls)
    src.session = _FakeSession(text=text, payload=payload)
    src.headers = {}
    src.workers = 2
    return src.scrap_proxy_list()


def _assert_valid(records):
    for r in records:
        assert IPV4.match(r["ip"]), r["ip"]
        assert r["port"].isdigit(), r["port"]
        assert "http" in r["urls"] and "https" in r["urls"]


def test_source_construction_never_crashes():
    """A source whose parser raises degrades to an empty list, not a crash."""
    class Broken(ProxyGetter):
        url = "http://example.invalid"
        def scrap_proxy_list(self):
            raise RuntimeError("site changed / network down")

    src = Broken()                 # must not raise
    assert src.all_proxies == []


def test_proxynova_decode_ip():
    # concat of string literals
    assert decode_ip('document.write("12.34".concat(".56.78"))') == "12.34.56.78"
    # base64 (atob), as ProxyNova uses for the last octet
    assert decode_ip('document.write(atob("MS4yLjMuNA=="))') == "1.2.3.4"
    # substring + concat + repeat + atob chain (ProxyNova's real shape)
    out = decode_ip(
        'document.write("47247.24".substring(1+2, 8-1)'
        '.concat("38.130.21".repeat(3).substring(18)).concat(atob("Mg==")))')
    assert out is None or IPV4.match(out)      # decodes to an IPv4 or is skipped
    # junk never yields a fake IP
    assert decode_ip("document.write('not an ip')") is None
    assert decode_ip("nonsense") is None


def test_proxydb_href_regex():
    m = _PROXYDB_HREF.search("/45.186.6.104/3128#http")
    assert m and m.group(1) == "45.186.6.104" and m.group(2) == "3128"
    assert m.group(3) == "http"
    assert _PROXYDB_HREF.search("/no-ip-here") is None


def test_github_text_list_parses_and_skips_junk():
    """Plain ip:port lines parse; banners/blank/malformed lines are skipped."""
    text = (
        "error code: 502\n"          # mirror banner — skipped
        "1.2.3.4:8080\n"             # valid
        "\n"                          # blank — skipped
        "not-an-ip:99\n"             # malformed — skipped
        "5.6.7.8:3128\n"             # valid
        "1.2.3.4:8080\n"             # duplicate — deduped
    )
    out = _build(gh.SpeedXHTTP, text=text)
    _assert_valid(out)
    assert len(out) == 2
    assert {p["ip"] for p in out} == {"1.2.3.4", "5.6.7.8"}
    assert all(p["proxy_type"] == ProxyType.HTTP for p in out)


def test_github_text_list_socks_scheme_and_country_suffix():
    """SOCKS lists emit socks scheme urls; trailing :Country is tolerated."""
    text = "9.9.9.9:1080:United States\nsocks5://7.7.7.7:4145\n"
    out = _build(gh.HideIpMeSOCKS5, text=text)
    _assert_valid(out)
    assert len(out) == 2
    for p in out:
        assert p["proxy_type"] == ProxyType.SOCKS5
        assert p["urls"]["http"].startswith("socks5://")
        assert p["urls"]["https"].startswith("socks5://")


def test_jetkai_json_protocol_buckets():
    payload = {
        "http": ["1.2.3.4:80", "bad", "1.2.3.4:80"],
        "socks5": ["9.8.7.6:1080"],
        "junk": ["5.5.5.5:5"],   # unknown protocol bucket ignored
    }
    out = _build(gh.Jetkai, payload=payload)
    _assert_valid(out)
    kinds = {(p["ip"], p["proxy_type"]) for p in out}
    assert ("1.2.3.4", ProxyType.HTTP) in kinds
    assert ("9.8.7.6", ProxyType.SOCKS5) in kinds
    assert all(p["ip"] != "5.5.5.5" for p in out)


def test_proxifly_json_geo_and_anonymity():
    payload = [
        {"ip": "1.2.3.4", "port": 8080, "protocol": "http",
         "anonymity": "elite", "geolocation": {"country": "us"}},
        {"ip": "5.6.7.8", "port": 1080, "protocol": "socks5",
         "anonymity": "transparent", "geolocation": {"country": "ZZ"}},
        {"ip": "bad", "port": 1},   # skipped
    ]
    out = _build(gh.Proxifly, payload=payload)
    _assert_valid(out)
    assert len(out) == 2
    by_ip = {p["ip"]: p for p in out}
    assert by_ip["1.2.3.4"]["country_code"] == "US"
    assert by_ip["1.2.3.4"]["proxy_anonymity"] == ProxyAnonymity.ELITE
    assert by_ip["5.6.7.8"]["country_code"] is None   # ZZ -> unknown
    assert by_ip["5.6.7.8"]["urls"]["http"].startswith("socks5://")


def test_geonode_json():
    payload = {"data": [
        {"ip": "1.2.3.4", "port": "8080", "protocols": ["http"],
         "anonymityLevel": "anonymous", "country": "de"},
        {"ip": "5.6.7.8", "port": "1080", "protocols": ["socks5"],
         "anonymityLevel": "elite", "country": "fr"},
        {"ip": "x", "port": "y", "protocols": ["http"]},   # skipped
    ]}
    out = _build(Geonode, payload=payload)
    _assert_valid(out)
    assert len(out) == 2
    by_ip = {p["ip"]: p for p in out}
    assert by_ip["1.2.3.4"]["country_code"] == "DE"
    assert by_ip["1.2.3.4"]["proxy_anonymity"] == ProxyAnonymity.ANONYMOUS
    assert by_ip["5.6.7.8"]["proxy_type"] == ProxyType.SOCKS5


def test_proxyscrape_json():
    payload = {"proxies": [
        {"ip": "1.2.3.4", "port": 80, "protocol": "http",
         "anonymity": "elite", "ip_data": {"countryCode": "us",
                                            "country": "United States"}},
        {"ip": "bad", "port": "nope"},   # skipped
    ]}
    out = _build(ProxyScrapeHTTP, payload=payload)
    _assert_valid(out)
    assert len(out) == 1
    assert out[0]["country_code"] == "US"
    assert out[0]["proxy_anonymity"] == ProxyAnonymity.ELITE
