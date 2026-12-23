"""Bring your own proxy source by subclassing ProxyGetter.

Useful when you have a paid proxy pool / internal API and don't want the
scraped public lists.

Run::

    python examples/custom_proxy_provider.py
"""
from anon_requests import RotatingProxySession
from anon_requests.proxy_sources import ProxyGetter


class MyProxies(ProxyGetter):
    """Serve proxies from a static list (swap in your own API call)."""

    def scrap_proxy_list(self) -> list[dict]:
        return [
            {"urls": {"http": "http://1.2.3.4:8080", "https": "http://1.2.3.4:8080"},
             "country_code": "US", "proxy_type": "http", "proxy_anonymity": "elite"},
            {"urls": {"http": "socks5://5.6.7.8:1080", "https": "socks5://5.6.7.8:1080"},
             "country_code": "DE", "proxy_type": "socks5", "proxy_anonymity": "elite"},
        ]


def main() -> None:
    session = RotatingProxySession(proxy_provider=MyProxies())
    print("using custom provider:", type(session.proxy_provider).__name__)
    # session.get("https://ipecho.net/plain", timeout=8)


if __name__ == "__main__":
    main()
