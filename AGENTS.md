# AGENTS.md

anon_requests sends HTTP requests through public proxies or Tor.

| Path | Content |
| :--- | :--- |
| `anon_requests/proxy.py` | `ProxyLeech`, `ProxySession`, `RotatingProxySession` |
| `anon_requests/tor.py` | `TorSession`, `RotatingTorSession` |
| `anon_requests/guard.py` | Proxy URL rules and the check that stops direct requests |
| `anon_requests/proxy_sources/` | One module for each list site. `ProxyGetter` is the base |
| `test/` | Tests. The fixtures of the list pages are in `test/fixtures/` |

Setup and tests:

```bash
uv venv
uv pip install --prerelease=allow -e ".[test]"
.venv/bin/pytest
```

Rules:

- A proxy session or a Tor session never sends a request without a proxy.
- `stem` stays in the `tor` extra.
- Never edit `anon_requests/version.py`.
