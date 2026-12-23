from anon_requests import RotatingProxySession
from anon_requests import ProxyType

# validate=True will check if all proxies are functioning (default False)
# validated proxies will be used first
# proxies that failed the check are dropped
# everytime it runs out of unused proxies, it will start reusing old ones
# pass ignore_bad=False to keep "bad" proxies as the last choice (default True)
with RotatingProxySession(proxy_type=ProxyType.SOCKS5, validate=True) \
        as session:
    for i in range(50):
        # every request rotates proxy before being made
        # a proxy that raises an error is replaced by the next one
        # will only repeat a proxy once all have been tried
        # after 10 failed proxies it raises NoMoreProxies (set max_tries to change this)
        response = session.get('https://ipecho.net/plain', timeout=5)
        print(response.text)  # the address of the proxy
