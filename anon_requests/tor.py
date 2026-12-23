from __future__ import annotations

import time
from typing import Any, Callable

import requests

from anon_requests.base_session import BaseSession
from anon_requests.guard import guard

try:
    import stem
    from stem.control import Controller
    from stem.process import launch_tor_with_config
except ImportError:  # the "tor" extra is not installed; TorSession says so
    stem = Controller = launch_tor_with_config = None


class TorSession(BaseSession):
    """A session routed through Tor, with control over the Tor circuit.

    If no Tor process is already listening on the given ports a new one is
    launched and owned by this session.
    """

    def __init__(
        self,
        proxy_port: int = 9050,
        ctrl_port: int = 9051,
        password: str | None = None,
        session_factory: Callable[[], requests.Session] = requests.Session,
        local_dns: bool = False,
    ) -> None:
        if stem is None:
            raise ImportError(
                "Tor sessions need the 'tor' extra: pip install 'anon_requests[tor]'")
        self.local_dns = local_dns
        self.session = None
        self.proxy_port = proxy_port
        self.ctrl_port = ctrl_port

        self._tor_proc = None
        if not self._tor_process_exists():
            self._tor_proc = self._launch_tor()

        self.ctrl = Controller.from_port(port=self.ctrl_port)
        self.ctrl.authenticate(password=password)

        super().__init__(session_factory=session_factory)

    def refresh_session(self) -> None:
        """Build a fresh session bound to the local Tor SOCKS proxy.

        The headers carry over; the cookies do not.
        """
        old = self.session
        self.session = self._session_factory()
        if old is not None:
            self.session.headers = old.headers.copy()
        guard(self.session, self.local_dns)
        scheme = "socks5" if self.local_dns else "socks5h"
        proxy = f"{scheme}://127.0.0.1:{self.proxy_port}"
        self.session.proxies = {"http": proxy, "https": proxy}

    def rotate_identity(self) -> None:
        """Request a new Tor circuit and rebuild the session."""
        self._new_circuit_async()
        time.sleep(self.ctrl.get_newnym_wait())
        self.refresh_session()

    def _tor_process_exists(self) -> bool:
        try:
            ctrl = Controller.from_port(port=self.ctrl_port)
            ctrl.close()
            return True
        except Exception:
            return False

    def _launch_tor(self):
        return launch_tor_with_config(
            config={
                "SocksPort": str(self.proxy_port),
                "ControlPort": str(self.ctrl_port),
            },
            take_ownership=True,
        )

    def close(self) -> None:
        """Close the session, controller, and any owned Tor process."""
        try:
            self.session.close()
        except Exception:
            pass

        try:
            self.ctrl.close()
        except Exception:
            pass

        if self._tor_proc:
            self._tor_proc.terminate()

    def _new_circuit_async(self) -> None:
        self.ctrl.signal(stem.Signal.NEWNYM)


class RotatingTorSession(TorSession):
    """A :class:`TorSession` that rotates the circuit before every request."""

    def request(self, *args: Any, **kwargs: Any) -> requests.Response:
        self.rotate_identity()
        return super().request(*args, **kwargs)

    def head(self, *args: Any, **kwargs: Any) -> requests.Response:
        self.rotate_identity()
        return super().head(*args, **kwargs)

    def options(self, *args: Any, **kwargs: Any) -> requests.Response:
        self.rotate_identity()
        return super().options(*args, **kwargs)

    def get(self, *args: Any, **kwargs: Any) -> requests.Response:
        self.rotate_identity()
        return super().get(*args, **kwargs)

    def post(self, *args: Any, **kwargs: Any) -> requests.Response:
        self.rotate_identity()
        return super().post(*args, **kwargs)

    def put(self, *args: Any, **kwargs: Any) -> requests.Response:
        self.rotate_identity()
        return super().put(*args, **kwargs)

    def patch(self, *args: Any, **kwargs: Any) -> requests.Response:
        self.rotate_identity()
        return super().patch(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> requests.Response:
        self.rotate_identity()
        return super().delete(*args, **kwargs)
