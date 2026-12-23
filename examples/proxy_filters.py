"""Filter proxies by type, anonymity and country.

Run::

    python examples/proxy_filters.py
"""
from anon_requests import ProxyAnonymity, ProxyType, RotatingProxySession


def main() -> None:
    # Elite SOCKS5 proxies, egressing from the US / Germany / Netherlands.
    with RotatingProxySession(
        proxy_type=ProxyType.SOCKS5,
        proxy_anonymity=ProxyAnonymity.ELITE,
        country_codes=["US", "DE", "NL"],
        validate=True,          # test each before use
    ) as session:
        for _ in range(3):
            print(session.get("https://ipecho.net/plain", timeout=8).text)


if __name__ == "__main__":
    main()
