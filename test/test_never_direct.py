"""No request of a proxy session goes out without a proxy, and no name is
resolved on the local machine. Offline: fake proxies on 127.0.0.1, a fake
target, and recorders for every connection and every DNS lookup."""
import copy
import os
import pickle
import socket
import socketserver
import threading

import pytest
import requests

from anon_requests import (ProxyRequired, ProxySession, RotatingProxySession,
                           RotatingTorSession, TorSession)
from anon_requests import tor
from anon_requests.proxy_sources import ProxyGetter
from anon_requests.proxy_sources.free_proxy_list import SocksProxy, SSLProxies

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
TARGET = "target.test"


def _read_head(sock):
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(4096)
        if not chunk:
            break
        data += chunk
    return data.decode("latin-1")


def _reply(sock, status="200 OK", extra=""):
    sock.sendall(f"HTTP/1.1 {status}\r\n{extra}Content-Length: 2\r\n"
                 "Connection: close\r\n\r\nok".encode())


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, handle):
        self.seen = []

        class Handler(socketserver.BaseRequestHandler):
            def handle(inner):
                handle(self, inner.request)

        super().__init__(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def port(self):
        return self.server_address[1]


def _http_proxy(server, sock):
    line = _read_head(sock).split("\r\n")[0]
    server.seen.append(line)
    if "/to-https" in line:
        _reply(sock, "302 Found", f"Location: https://{TARGET}/secure\r\n")
    elif line.startswith("CONNECT"):
        _reply(sock, "502 Bad Gateway")
    else:
        _reply(sock)


def _socks5(server, sock):
    sock.recv(1024)
    sock.sendall(b"\x05\x00")
    request = sock.recv(1024)
    if request[3] == 3:
        server.seen.append(("name", request[5:5 + request[4]].decode()))
    else:
        server.seen.append(("address", socket.inet_ntoa(request[4:8])))
    sock.sendall(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
    _read_head(sock)
    _reply(sock)


def _socks4(server, sock):
    request = sock.recv(1024)
    if request[4:7] == b"\x00\x00\x00":
        server.seen.append(("name", request[8:].split(b"\x00")[1].decode()))
    else:
        server.seen.append(("address", socket.inet_ntoa(request[4:8])))
    sock.sendall(b"\x00\x5a\x00\x00\x00\x00\x00\x00")
    _read_head(sock)
    _reply(sock)


@pytest.fixture
def net(monkeypatch):
    """Fake servers, plus records of the lookups and of the direct connections."""
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)

    class Net:
        http = _Server(_http_proxy)
        env = _Server(_http_proxy)
        socks5 = _Server(_socks5)
        socks4 = _Server(_socks4)
        target = _Server(lambda server, sock: (server.seen.append(_read_head(sock)),
                                               _reply(sock)))
        lookups = []

    real = socket.getaddrinfo

    def getaddrinfo(host, port, *args, **kwargs):
        if host == TARGET:
            Net.lookups.append(host)
            # a client that goes direct reaches the fake target
            return real("127.0.0.1", Net.target.port, *args, **kwargs)
        return real(host, port, *args, **kwargs)

    def gethostbyname(host):
        if host == TARGET:
            Net.lookups.append(host)
            return "127.0.0.1"
        return host

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(socket, "gethostbyname", gethostbyname)
    yield Net
    for server in (Net.http, Net.env, Net.socks5, Net.socks4, Net.target):
        server.shutdown()
        server.server_close()


def _entry(url, **more):
    return {"ip": "127.0.0.1", "urls": {"http": url, "https": url} if url else {}, **more}


class _Getter(ProxyGetter):
    def __init__(self, entries):
        self.entries = entries
        super().__init__()

    def scrap_proxy_list(self):
        return self.entries


def _proxy_session(cls, *entries, **kwargs):
    return cls(proxy_provider=_Getter(list(entries)), **kwargs)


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


@pytest.fixture
def fake_tor(monkeypatch):
    monkeypatch.setattr(tor, "Controller", _Controller)


def _leaks(net):
    return net.lookups, net.target.seen


@pytest.mark.parametrize("cls", [ProxySession, RotatingProxySession])
@pytest.mark.parametrize("urls", [{}, {"http": "127.0.0.1", "https": "http://:80"},
                                  {"http": "ftp://127.0.0.1:1"}])
def test_entry_without_a_proxy_is_dropped(net, cls, urls, caplog):
    getter = _Getter([{"ip": "203.0.113.1", "urls": urls}])
    assert getter.all_proxies == []
    assert "dropped" in caplog.text


@pytest.mark.parametrize("cls", [ProxySession, RotatingProxySession])
def test_emptied_session_sends_nothing(net, cls):
    session = _proxy_session(cls, _entry(f"127.0.0.1:{net.http.port}"))
    session.session.proxies = {}
    with pytest.raises(ProxyRequired):
        session.session.get(f"http://{TARGET}/")
    with pytest.raises(ProxyRequired):
        session.set_proxy({})
    assert _leaks(net) == ([], [])


@pytest.mark.parametrize("cls", [TorSession, RotatingTorSession])
def test_tor_session_without_a_proxy_sends_nothing(net, fake_tor, cls):
    session = cls()
    session.session.proxies = {}
    with pytest.raises(ProxyRequired):
        session.session.get(f"http://{TARGET}/")
    with pytest.raises(ProxyRequired):
        session.session.get(f"http://{TARGET}/", proxies={"http": None})
    assert _leaks(net) == ([], [])


@pytest.mark.parametrize("cls", [ProxySession, RotatingProxySession])
def test_environment_does_not_change_the_route(net, cls, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setenv("HTTP_PROXY", f"http://127.0.0.1:{net.env.port}")
    session = _proxy_session(cls, _entry(f"127.0.0.1:{net.http.port}"))
    assert session.get(f"http://{TARGET}/").status_code == 200
    assert net.http.seen == [f"GET http://{TARGET}/ HTTP/1.1"]
    assert net.env.seen == []
    assert _leaks(net) == ([], [])


def test_redirect_to_a_scheme_without_a_proxy_is_refused(net):
    getter = _Getter([{"ip": "x", "urls": {"http": f"127.0.0.1:{net.http.port}"}}])
    session = ProxySession(proxy_provider=getter)
    with pytest.raises(ProxyRequired):
        session.get(f"http://{TARGET}/to-https")
    assert net.http.seen == [f"GET http://{TARGET}/to-https HTTP/1.1"]
    assert _leaks(net) == ([], [])


@pytest.mark.parametrize("cls", [ProxySession, RotatingProxySession])
@pytest.mark.parametrize("given", ["http", "https"])
@pytest.mark.parametrize("version", [5, 4])
def test_a_socks_url_for_one_scheme_serves_both(net, cls, given, version):
    """A SOCKS proxy carries any TCP, so the other scheme takes the same URL."""
    server = net.socks5 if version == 5 else net.socks4
    url = f"socks{version}://127.0.0.1:{server.port}"
    session = _proxy_session(cls, {"ip": "127.0.0.1", "urls": {given: url}})
    assert set(session.current_proxy) == {"http", "https"}
    assert len(set(session.current_proxy.values())) == 1
    assert _leaks(net) == ([], [])


def test_redirect_to_https_stays_on_the_socks_proxy(net):
    """A transport with its own redirects picks the proxy of each hop from the
    mapping that it gets."""
    hops = []

    class Own(requests.Session):
        def request(self, method, url, **kwargs):
            hops.append(requests.utils.select_proxy(f"https://{TARGET}/", kwargs["proxies"]))

    url = f"socks5://127.0.0.1:{net.socks5.port}"
    session = _proxy_session(ProxySession, {"ip": "127.0.0.1", "urls": {"http": url}},
                             session_factory=Own)
    session.get(f"http://{TARGET}/")
    assert hops == [f"socks5h://127.0.0.1:{net.socks5.port}"]
    assert session.session._anon_guarded  # unblock_requests reads it


def test_dead_proxy_has_no_direct_fallback(net):
    dead = socket.socket()
    dead.bind(("127.0.0.1", 0))
    session = _proxy_session(ProxySession, _entry(f"127.0.0.1:{dead.getsockname()[1]}"))
    with pytest.raises(requests.ConnectionError):
        session.get(f"http://{TARGET}/", timeout=2)
    dead.close()
    assert _leaks(net) == ([], [])


@pytest.mark.parametrize("cls", [ProxySession, RotatingProxySession])
@pytest.mark.parametrize("version", [5, 4])
def test_socks_proxy_resolves_the_name(net, cls, version):
    server = net.socks5 if version == 5 else net.socks4
    session = _proxy_session(cls, _entry(f"socks{version}://127.0.0.1:{server.port}"))
    assert session.get(f"http://{TARGET}/", timeout=5).status_code == 200
    session.set_proxy({"http": f"socks{version}://127.0.0.1:{server.port}"})
    assert session.session.get(f"http://{TARGET}/", timeout=5).status_code == 200
    assert server.seen == [("name", TARGET)] * 2
    assert _leaks(net) == ([], [])


@pytest.mark.parametrize("cls", [TorSession, RotatingTorSession])
def test_tor_resolves_the_name(net, fake_tor, cls):
    session = cls(proxy_port=net.socks5.port)
    assert session.get(f"http://{TARGET}/", timeout=5).status_code == 200
    assert net.socks5.seen == [("name", TARGET)]
    assert _leaks(net) == ([], [])


def test_local_dns_only_when_asked(net):
    session = _proxy_session(ProxySession, _entry(f"127.0.0.1:{net.http.port}"),
                             local_dns=True)
    session.set_proxy({"http": f"socks5://127.0.0.1:{net.socks5.port}"})
    session.get(f"http://{TARGET}/", timeout=5)
    assert net.socks5.seen == [("address", "127.0.0.1")]
    assert net.lookups == [TARGET]


def test_transport_with_its_own_request(net, monkeypatch):
    """A transport that does not use the adapters gets the proxy, or nothing."""
    calls = []

    class Own(requests.Session):
        def request(self, method, url, **kwargs):
            calls.append(kwargs.get("proxies"))

    session = _proxy_session(ProxySession, _entry(f"127.0.0.1:{net.http.port}"),
                             session_factory=Own)
    session.get(f"http://{TARGET}/")
    assert calls == [{"http": f"http://127.0.0.1:{net.http.port}",
                      "https": f"http://127.0.0.1:{net.http.port}"}]
    monkeypatch.setenv("no_proxy", TARGET)
    with pytest.raises(ProxyRequired):
        session.get(f"http://{TARGET}/")
    assert len(calls) == 1


def _source(cls, name):
    class Page:
        with open(os.path.join(FIXTURES, name + ".html"), "rb") as f:
            content = f.read()

    source = cls.__new__(cls)
    source.session = type("S", (), {"get": lambda self, *a, **k: Page})()
    source.headers = {}
    return source.scrap_proxy_list()


@pytest.mark.parametrize("cls,name,prefix", [(SocksProxy, "socksproxy", "socks"),
                                             (SSLProxies, "sslproxies", "")])
def test_source_reads_the_columns_by_name(cls, name, prefix):
    entries = _source(cls, name)
    assert len(entries) == 3
    for entry in entries:
        address = f"{entry['ip']}:{entry['port']}"
        assert entry["ip"].count(".") == 3 and entry["port"].isdigit()
        assert entry["urls"]["http"].startswith(prefix)
        assert entry["urls"]["http"].endswith(address)


@pytest.mark.parametrize("cls", [ProxySession, TorSession])
@pytest.mark.parametrize("duplicate", [pickle.dumps, copy.copy, copy.deepcopy])
def test_the_inner_session_cannot_lose_the_guard(net, fake_tor, cls, duplicate):
    if cls is TorSession:
        session = cls()
    else:
        session = _proxy_session(cls, _entry(f"127.0.0.1:{net.http.port}"))
    with pytest.raises(TypeError, match="pickled or copied"):
        duplicate(session.session)


def test_local_dns_applies_to_the_proxies_of_a_provider(net):
    entry = _entry(f"socks5://127.0.0.1:{net.socks5.port}")
    session = _proxy_session(ProxySession, dict(entry), local_dns=True)
    assert session.get(f"http://{TARGET}/", timeout=5).status_code == 200
    assert net.socks5.seen == [("address", "127.0.0.1")]
    assert _proxy_session(ProxySession, dict(entry)).current_proxy["http"].startswith("socks5h:")
