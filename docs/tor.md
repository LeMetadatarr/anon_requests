# Tor

Route requests through the Tor network and get a new exit identity on demand.

## Requirements

- A `tor` binary on the host. If none is already running on the configured
  ports, `anon_requests` launches one and tears it down with the session.
- The `stem` control library, to talk to Tor's control port:
  `pip install 'anon_requests[tor]'`. Without it, `TorSession` and
  `RotatingTorSession` raise `ImportError`.
- Tor's SOCKS proxy (default `9050`) and control port (default `9051`).

If you run your own Tor with a control password, set it in your `torrc`
(`HashedControlPassword`) and pass the plaintext as `password=`.

## Rotating identity per request

```python
from anon_requests import RotatingTorSession

with RotatingTorSession(proxy_port=9050, ctrl_port=9051,
                        password="MYSUPERSAFEPSWD") as session:
    for _ in range(5):
        print(session.get("https://ipecho.net/plain").text)  # new circuit each call
```

`RotatingTorSession` signals Tor for a **new circuit before every request**, so
each call exits from a (likely) different node.

## One circuit for the session

```python
from anon_requests import TorSession

with TorSession() as session:        # defaults: 9050 / 9051, no password
    session.get(url)
    session.get(url2)                # same circuit
    session.rotate_identity()        # request a fresh circuit manually
```

## How it works

- The inner `requests.Session` is bound to `socks5://localhost:<proxy_port>` for
  both http and https.
- `rotate_identity()` uses the Tor control port (via `stem`) to request a new
  circuit (NEWNYM).
- If the session launched its own Tor process, `close()` (and the `with` exit)
  terminates it; an externally-managed Tor is left running.

## Caveats

- New circuit ≠ guaranteed new IP — Tor may reuse an exit node. Rotation reduces
  but doesn't eliminate repeats.
- Tor exit IPs are widely blocklisted; many sites challenge or refuse them. This
  is where composing with an anti-bot transport helps — see
  [composition.md](composition.md).
- SOCKS5 over Tor needs `PySocks` (pulled in as a dependency).
