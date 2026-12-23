"""Offline import and composability tests. No network/Tor/proxies required."""

import subprocess
import sys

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


def test_close_releases_the_inner_session():
    """Regression: close() used to be a no-op, leaking the requests.Session
    (and its connection pool) instead of releasing it."""
    session = BaseSession()
    inner = session.session
    closed = []
    inner.close = lambda: closed.append(True)
    session.close()
    assert closed == [True]


def test_context_manager_closes_session():
    closed = []
    with BaseSession() as session:
        session.session.close = lambda: closed.append(True)
    assert closed == [True]


def test_without_stem_the_import_works_and_tor_names_the_extra():
    code = """
import sys
sys.modules["stem"] = None
import anon_requests
for cls in (anon_requests.TorSession, anon_requests.RotatingTorSession):
    try:
        cls()
    except ImportError as error:
        assert "anon_requests[tor]" in str(error), error
    else:
        raise AssertionError("no ImportError")
"""
    subprocess.run([sys.executable, "-c", code], check=True)
