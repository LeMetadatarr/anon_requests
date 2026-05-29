"""Offline import and composability tests. No network/Tor/proxies required."""

import requests

import anon_requests
from anon_requests.base_session import BaseSession


def test_public_exports():
    for name in (
        "TorSession",
        "RotatingTorSession",
        "ProxySession",
        "ProxyType",
        "ProxyAnonymity",
        "ProxyLeech",
        "RotatingProxySession",
        "NoMoreProxies",
    ):
        assert hasattr(anon_requests, name)


def test_default_session_factory():
    session = BaseSession()
    assert isinstance(session.session, requests.Session)


def test_session_factory_is_honored():
    sentinel = requests.Session()
    sentinel.headers["X-Sentinel"] = "yes"

    calls = []

    def factory():
        calls.append(1)
        return sentinel

    session = BaseSession(session_factory=factory)
    assert session.session is sentinel
    assert session.session.headers["X-Sentinel"] == "yes"
    assert len(calls) == 1


def test_refresh_rebuilds_via_factory():
    built = []

    def factory():
        s = requests.Session()
        built.append(s)
        return s

    session = BaseSession(session_factory=factory)
    first = session.session
    session.refresh_session()
    assert session.session is not first
    assert len(built) == 2
