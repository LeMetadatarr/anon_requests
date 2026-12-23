# anon_requests
<!-- agent-hint
covers: what the library does, install, one example, links
source: anon_requests/__init__.py, anon_requests/proxy.py, anon_requests/guard.py, pyproject.toml
generated: no
verify: python ../.github/scripts/check_examples.py
see: docs/index.md
-->

`anon_requests` sends HTTP requests through public proxies or through Tor. The requests that you send with a proxy session or a Tor session do not go out without a proxy; [Your own transport](docs/composition.md) gives the one exception. The public proxy lists are downloaded directly when the session is made, so the list sites see your address.

## Install

Python 3.11 or later.

```bash
git clone https://github.com/LeMetadatarr/anon_requests
cd anon_requests
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow .
```

The Tor sessions need the extra `anon_requests[tor]`: `uv pip install --prerelease=allow ".[tor]"`.

## Example

This example sends nothing to the network. The proxy address is made up, and an adapter answers in place of the proxy. The provider gives a SOCKS proxy for `https` only, and the `http` request uses it too.

```python
import requests
from anon_requests import ProxySession
from anon_requests.proxy_sources import ProxyGetter


class OneProxy(ProxyGetter):
    def scrap_proxy_list(self):
        return [{"urls": {"https": "socks5://192.0.2.1:1080"}}]


class ShowProxy(requests.adapters.BaseAdapter):
    def send(self, request, proxies=None, **kwargs):
        response = requests.Response()
        response.status_code, response.url, response.request = 200, request.url, request
        response._content = proxies["http"].encode()
        return response

    def close(self):
        pass


def factory():
    session = requests.Session()
    session.mount("http://", ShowProxy())
    return session


with ProxySession(proxy_provider=OneProxy(), session_factory=factory) as session:
    print(session.get("http://example.com/").text)
```

```text
socks5h://192.0.2.1:1080
```

Without `proxy_provider`, the session reads the public proxy lists. See [Proxies](docs/proxies.md).

## Documentation

| Page | Content |
| :--- | :--- |
| [Index](docs/index.md) | The reading order |
| [Proxies](docs/proxies.md) | Proxy sessions, filters, SOCKS, your own list, errors |
| [Tor](docs/tor.md) | Tor sessions and circuits |
| [Your own transport](docs/composition.md) | `session_factory` and its limits |

## Related project

[unblock_requests](https://github.com/LeMetadatarr/unblock_requests) is a transport for sites that block plain requests. It can run under `anon_requests`.
