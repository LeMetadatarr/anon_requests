"""The rotating session ends, and the headers name only decodable encodings."""
import signal

import pytest
import requests

from anon_requests import NoMoreProxies, ProxySession, ProxyType, RotatingProxySession
from anon_requests.proxy_sources import ProxyGetter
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
