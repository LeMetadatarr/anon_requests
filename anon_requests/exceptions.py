import requests


class NoMoreProxies(StopIteration):
    """Raised when no usable proxy remains for the requested filters."""


class ProxyRequired(requests.exceptions.ProxyError):
    """A request had no valid proxy, so it was not sent."""
