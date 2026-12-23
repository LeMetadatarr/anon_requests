# anon_requests documentation
<!-- agent-hint
covers: reading order
source: anon_requests/__init__.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: ../README.md
-->

`anon_requests` sends HTTP requests through public proxies or through Tor. The [README](../README.md) has the install commands and a first example.

| Page | What you get |
| :--- | :--- |
| [Proxies](proxies.md) | A session that uses public proxies or your own list |
| [Tor](tor.md) | A session that uses Tor and changes the circuit |
| [Your own transport](composition.md) | A different `requests.Session` under the proxy |
