# Tor
<!-- agent-hint
covers: TorSession, RotatingTorSession, requirements, circuits
source: anon_requests/tor.py, pyproject.toml
generated: no
verify: python ../.github/scripts/check_examples.py
see: proxies.md
-->

`TorSession` sends requests through the Tor SOCKS port of this machine. `RotatingTorSession` asks Tor for a new circuit before each request.

## Requirements

- The extra `anon_requests[tor]`, which installs `stem`. Without it, both classes raise `ImportError`.
- A `tor` program. When no Tor answers on the control port, the session starts one and stops it at the end.
- A Tor that runs already needs its control port open, with `ControlPort 9051` in `torrc`.

## Use

The blocks below connect to Tor, so the documentation check does not run them.

```bash
uv pip install --prerelease=allow ".[tor]"
```

```py
from anon_requests import RotatingTorSession, TorSession

url = "https://example.com/"
with TorSession() as session:          # ports 9050 and 9051, no password
    session.get(url)
    session.rotate_identity()          # new circuit

with RotatingTorSession(password="YOUR_CONTROL_PASSWORD") as session:
    session.get(url)                   # new circuit before each request
```

| Argument | Default | Meaning |
| :--- | :--- | :--- |
| `proxy_port` | `9050` | SOCKS port |
| `ctrl_port` | `9051` | Control port |
| `password` | `None` | Password of the control port (`HashedControlPassword` in `torrc`) |
| `session_factory` | `requests.Session` | Builds the inner session |
| `local_dns` | `False` | `True` resolves host names on this machine |

## Circuits

Tor asks for a wait between two new circuits, and the session waits for that time. So a request of a `RotatingTorSession` can wait. A new circuit keeps the headers and drops the cookies. A new circuit does not guarantee a new exit address. Many sites block Tor exit addresses.

---
[← Prev](proxies.md) · [Home](index.md) · [Next →](composition.md)
