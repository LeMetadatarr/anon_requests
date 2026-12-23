from __future__ import annotations

from typing import Any, Callable

import requests


class BaseSession:
    """Base wrapper around a ``requests.Session``.

    The wrapped session is built lazily by ``session_factory`` so callers can
    supply any ``requests.Session`` subclass as the underlying transport (for
    example an anti-bot session that bypasses Cloudflare). Proxy, header and
    identity settings are applied to whatever session the factory returns, so
    rotation and a custom transport compose cleanly.
    """

    def __init__(
        self,
        session_factory: Callable[[], requests.Session] = requests.Session,
    ) -> None:
        self._session_factory = session_factory
        self.refresh_session()

    def close(self) -> None:
        """Release any resources held by the session."""
        self.session.close()

    def refresh_session(self) -> None:
        """Build a fresh inner session and rotate the identity."""
        self.session = self._session_factory()
        self.rotate_identity()

    def rotate_identity(self) -> None:
        """Apply a new anonymity identity to the current session."""

    @property
    def headers(self):
        """The headers of the inner session."""
        return self.session.headers

    @property
    def cookies(self):
        """The cookie jar of the inner session."""
        return self.session.cookies

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        return self.session.request(method, url, **kwargs)

    def head(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self.session.head(*args, **kwargs)

    def options(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self.session.options(*args, **kwargs)

    def get(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self.session.get(*args, **kwargs)

    def post(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self.session.post(*args, **kwargs)

    def put(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self.session.put(*args, **kwargs)

    def patch(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self.session.patch(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> requests.Response:
        return self.session.delete(*args, **kwargs)

    def __enter__(self) -> "BaseSession":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
