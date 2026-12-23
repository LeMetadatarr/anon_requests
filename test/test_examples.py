import runpy
from pathlib import Path

from anon_requests import ProxyAnonymity, ProxySession, ProxyType

EXAMPLES = Path(__file__).parents[1] / "examples"


def test_custom_provider_entries_match_the_filters():
    provider = runpy.run_path(str(EXAMPLES / "custom_proxy_provider.py"))["MyProxies"]()
    with ProxySession(proxy_provider=provider, proxy_type=ProxyType.SOCKS5,
                      proxy_anonymity=ProxyAnonymity.ELITE, country_codes=["DE"]) as session:
        assert session.current_proxy["https"] == "socks5h://5.6.7.8:1080"
