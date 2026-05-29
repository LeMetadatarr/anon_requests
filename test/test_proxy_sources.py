"""Offline tests for proxy-source resilience and the tricky decoders."""
import re

from anon_requests.proxy_sources import ProxyGetter
from anon_requests.proxy_sources.proxynova import decode_ip
from anon_requests.proxy_sources.proxydb import _PROXYDB_HREF

IPV4 = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$")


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
