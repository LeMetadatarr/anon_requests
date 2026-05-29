"""Layer HTTP caching under rotation via the session_factory.

The inner transport is just a requests.Session, so a CachedSession (from
requests_cache, a dependency) drops straight in — rotated requests get cached.

Run::

    python examples/cached_transport.py
"""
import requests_cache

from anon_requests import RotatingProxySession


def main() -> None:
    session = RotatingProxySession(
        session_factory=lambda: requests_cache.CachedSession(
            "anon_cache", expire_after=3600),
    )
    print("inner transport:", type(session.session).__name__)   # CachedSession
    # First call hits the network through a proxy; repeats are served from cache.
    # session.get("https://example.com")


if __name__ == "__main__":
    main()
