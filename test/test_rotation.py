"""The rotating session ends, and the headers name only decodable encodings."""
import os
import signal

import pytest
import requests

from anon_requests import (NoMoreProxies, ProxyRequired, ProxySession, ProxyType,
                           RotatingProxySession, RotatingTorSession, TorSession, tor)
from anon_requests.proxy_sources import ProxyGetter
from anon_requests.proxy_sources.free_proxy_list import SocksProxy, SSLProxies
from anon_requests.utils import headers_list


@pytest.fixture(autouse=True)
def limit():
    """A request that loops for ever fails the test."""
    class Hung(BaseException):
        pass

    def fire(*args):
        raise Hung("the request did not return")

    signal.signal(signal.SIGALRM, fire)
    signal.alarm(5)
    yield
    signal.alarm(0)


def _entry(n, **more):
    url = f"http://127.0.0.1:{n}"
    return {"ip": "127.0.0.1", "port": str(n), "urls": {"http": url, "https": url}, **more}


class _Getter(ProxyGetter):
    def __init__(self, entries):
        self.entries = entries
        super().__init__()

    def scrap_proxy_list(self):
        return list(self.entries)


class _Dead(requests.Session):
    """Every request fails; the class records the proxy of each one."""
    tried = []

    def get(self, url, **kwargs):
        self.tried.append(self.proxies["http"])
        raise requests.ConnectionError("dead")

    post = put = patch = delete = get


@pytest.fixture
def tried():
    _Dead.tried = []
    return _Dead.tried


@pytest.mark.parametrize("verb", ["get", "post", "put", "patch", "delete"])
def test_dead_proxies_end_in_an_error(tried, verb):
    session = RotatingProxySession(proxy_provider=_Getter([_entry(1)]),
                                   session_factory=_Dead, max_tries=3)
    tried.clear()
    with pytest.raises(NoMoreProxies) as error:
        getattr(session, verb)("http://target.test/")
    assert isinstance(error.value.__cause__, requests.ConnectionError)
    assert len(tried) == 3


def test_no_match_ends_in_an_error(tried):
    with pytest.raises(NoMoreProxies):
        RotatingProxySession(proxy_provider=_Getter([_entry(1)]), session_factory=_Dead,
                             proxy_type=ProxyType.SOCKS5).get("http://target.test/")
    assert tried == []


def test_one_proxy_for_each_try(tried):
    session = RotatingProxySession(
        proxy_provider=_Getter([_entry(n) for n in range(1, 9)]),
        session_factory=_Dead, max_tries=3)
    before = len(session.proxy_provider.used_proxies)
    with pytest.raises(NoMoreProxies):
        session.get("http://target.test/")
    assert len(session.proxy_provider.used_proxies) - before == 3


@pytest.mark.parametrize("cls", [ProxySession, RotatingProxySession])
def test_bad_proxy_is_the_last_choice(cls):
    getter = _Getter([_entry(1), _entry(2)])
    getter.bad_proxies = [getter.all_proxies[0]]
    session = cls(proxy_provider=getter, ignore_bad=False)
    assert session.current_proxy["http"].endswith(":2")
    session.rotate_identity()
    assert session.current_proxy["http"].endswith(":1")


def test_bad_proxy_is_never_used_by_default():
    getter = _Getter([_entry(1)])
    getter.bad_proxies = [getter.all_proxies[0]]
    with pytest.raises(NoMoreProxies):
        ProxySession(proxy_provider=getter)


@pytest.mark.parametrize("field,value", [("proxy_type", ProxyType.HTTP),
                                         ("proxy_anonymity", "elite"),
                                         ("country_code", "PT")])
def test_entry_without_the_filtered_key_does_not_match(field, value):
    getter = _Getter([_entry(1), _entry(2, **{field: value})])
    assert getter.get(**{field: value})["port"] == "2"


def test_headers_leave_the_encoding_to_the_client():
    assert not [h for h in headers_list if "Accept-Encoding" in h]


class _Echo(requests.adapters.BaseAdapter):
    """Answers every request and records it with its proxies."""
    sent = []

    def send(self, request, **kwargs):
        self.sent.append((request.method, request.headers.get("X-Caller"),
                          kwargs["proxies"]["http"]))
        response = requests.Response()
        response.status_code, response.url, response._content = 200, request.url, b"ok"
        return response

    def close(self):
        pass


def _echo_session():
    session = requests.Session()
    session.mount("http://", _Echo())
    return session


class _Controller:
    @classmethod
    def from_port(cls, port):
        return cls()

    def authenticate(self, password=None):
        pass

    def signal(self, name):
        pass

    def get_newnym_wait(self):
        return 0

    def close(self):
        pass


@pytest.fixture(params=[ProxySession, RotatingProxySession, TorSession, RotatingTorSession])
def any_session(request, monkeypatch):
    _Echo.sent = []
    monkeypatch.setattr(tor, "Controller", _Controller)
    kwargs = {"session_factory": _echo_session}
    if issubclass(request.param, ProxySession):
        kwargs["proxy_provider"] = _Getter([_entry(1)])
    with request.param(**kwargs) as session:
        yield session


def test_session_interface(any_session):
    any_session.headers.update({"X-Caller": "yes"})
    for method in ("GET", "HEAD", "OPTIONS"):
        assert any_session.request(method, "http://target.test/").status_code == 200
    any_session.head("http://target.test/")
    any_session.options("http://target.test/")
    any_session.cookies.set("a", "b")
    assert [sent[:2] for sent in _Echo.sent] == [
        (m, "yes") for m in ("GET", "HEAD", "OPTIONS", "HEAD", "OPTIONS")]
    assert all(proxy for *_, proxy in _Echo.sent)


def test_request_goes_through_the_guard(any_session):
    any_session.session.proxies = {}
    if isinstance(any_session, (RotatingProxySession, RotatingTorSession)):
        any_session.rotate_identity = lambda: None
    with pytest.raises((ProxyRequired, NoMoreProxies)):
        any_session.request("GET", "http://target.test/")
    assert _Echo.sent == []


def _page(cls, name):
    with open(os.path.join(os.path.dirname(__file__), "fixtures", name + ".html"), "rb") as f:
        content = f.read()
    source = cls.__new__(cls)
    page = type("Page", (), {"content": content})
    source.session = type("S", (), {"get": lambda self, *a, **k: page})()
    source.headers = {}
    return source


@pytest.mark.parametrize("cls,name,codes", [(SocksProxy, "socksproxy", ["IN", "VN", "TH"]),
                                            (SSLProxies, "sslproxies", ["CA", "GB", "US"])])
def test_country_code_comes_from_the_flag(cls, name, codes):
    assert [p["country_code"] for p in _page(cls, name).scrap_proxy_list()] == codes


def test_country_codes_of_a_caller_match(caplog):
    getter = _Getter([_entry(1, country_code="pt"), _entry(2, country_code="Lisbon, PT")])
    session = ProxySession(proxy_provider=getter, country_codes=["Pt"])
    assert session.current_proxy["http"].endswith(":1")
    assert "unknown country 'Lisbon, PT'" in caplog.text


def test_a_country_name_is_refused():
    with pytest.raises(ValueError, match="two-letter"):
        ProxySession(proxy_provider=_Getter([_entry(1)]), country_codes=["Portugal"])


def test_no_more_proxies_says_why():
    getter = _Getter([_entry(1, country_code="US"), _entry(2, country_code="DE")])
    with pytest.raises(NoMoreProxies) as error:
        ProxySession(proxy_provider=getter, country_codes=["PT"])
    assert str(error.value) == ("no proxy left: 2 entries, 2 usable for this provider, "
                                "0 with country_code PT, 0 not used yet, "
                                "0 that passed validation")
