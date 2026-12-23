import logging
import random
import requests_cache
from enum import Enum
from anon_requests.exceptions import NoMoreProxies
from anon_requests.guard import guard, proxy_urls
from anon_requests.utils import get_headers
import concurrent.futures
import requests


class ProxyAnonymity(str, Enum):
    TRANSPARENT = "transparent"
    ANONYMOUS = "anonymous"
    DISTORTING = "distorting"
    ELITE = "elite"
    ANY = "any"


class ProxyType(str, Enum):
    HTTP = "http"
    HTTPS = "https"
    SOCKS4 = "socks4"
    SOCKS5 = "socks5"
    ANY = "any"


LOG = logging.getLogger(__name__)


def _usable(proxies: list) -> list:
    """The entries that have a valid proxy URL, their URLs made usable."""
    usable = []
    for proxy in proxies:
        given = proxy_urls(proxy.get("urls"), local_dns=True)
        urls = proxy_urls(given)
        if urls:
            proxy["urls"] = urls
            code = proxy.get("country_code")
            if code and len(code) == 2:
                proxy["country_code"] = code.upper()
            elif code:
                LOG.warning("unknown country %r: no country_codes filter matches it", code)
            if urls != given:  # for a session with local_dns=True
                proxy["local_dns_urls"] = given
            usable.append(proxy)
        else:
            LOG.warning("proxy entry dropped, no valid proxy URL: %s", proxy.get("ip"))
    return usable


class ProxyGetter:
    url = "google.com"
    #: give a proxy that failed validation when no other one matches
    use_bad = False

    def __init__(self, proxy_type=ProxyType.ANY,
                 proxy_anonymity=ProxyAnonymity.ANY, headers=None, ttl=120,
                 verbose=False, workers=20,
                 test_url='http://ipecho.net/plain', timeout=5):
        self.used_proxies = []
        self.bad_proxies = []
        self.good_proxies = []
        # cache for 2 minutes between scrapping new proxy list
        self.session = requests_cache.CachedSession(expire_after=ttl,
                                                    backend="memory")
        self.headers = headers or get_headers()
        self.headers['Referer'] = self.url
        self.verbose = verbose
        self.workers = workers
        self.test_url = test_url
        self.timeout = timeout
        self.proxy_type = proxy_type
        self.proxy_anonymity = proxy_anonymity
        # Public proxy sites change/die often; a parsing or network failure in
        # one source must never crash construction — degrade to an empty list.
        try:
            self.all_proxies = _usable(self.scrap_proxy_list())
        except Exception as e:
            if self.verbose:
                print(f"{self.__class__.__name__} scrape failed: {e}")
            self.all_proxies = []

    def get(self, proxy_anonymity=ProxyAnonymity.ANY,
            proxy_type=ProxyType.ANY, country_code=None, reuse=False):

        # previous filtered list of good proxies
        good_proxies = list(self.good_proxies)

        # scrap fresh
        proxies = self.get_proxy_list()
        steps = [f"{len(self.all_proxies)} entries",
                 f"{len(proxies)} usable for this provider"]

        # filter by proxy anonymity
        if proxy_anonymity != ProxyAnonymity.ANY:
            proxies = [p for p in proxies if
                       p.get("proxy_anonymity") == proxy_anonymity]
            good_proxies = [p for p in good_proxies if
                            p.get("proxy_anonymity") == proxy_anonymity]

        if proxy_anonymity not in (None, "any"):
            steps.append(f"{len(proxies)} with proxy_anonymity {str.__str__(proxy_anonymity)}")

        # filter by proxy type
        if proxy_type != ProxyType.ANY:
            proxies = [p for p in proxies if p.get("proxy_type") == proxy_type]
            good_proxies = [p for p in good_proxies if
                            p.get("proxy_type") == proxy_type]

        if proxy_type not in (None, "any"):
            steps.append(f"{len(proxies)} with proxy_type {str.__str__(proxy_type)}")

        # filter by country
        if country_code:
            proxies = [p for p in proxies if
                       p.get("country_code") == country_code]
            good_proxies = [p for p in good_proxies if
                            p.get("country_code") == country_code]

        if country_code not in (None, "any"):
            steps.append(f"{len(proxies)} with country_code {str.__str__(country_code)}")

        # don't get same proxy twice
        if not reuse:
            proxies = [p for p in proxies if p not in self.used_proxies]
            good_proxies = [p for p in good_proxies if
                            p not in self.used_proxies]

        if not reuse:
            steps.append(f"{len(proxies)} not used yet")

        # proxies that failed validation: never, or as the last choice
        usable = [p for p in proxies if p not in self.bad_proxies]
        if usable or not self.use_bad:
            proxies = usable

        if len(good_proxies):
            proxy = random.choice(good_proxies)
        else:
            if not len(proxies):
                steps.append(f"{len(proxies)} that passed validation")
                raise NoMoreProxies("no proxy left: " + ", ".join(steps))
            proxy = random.choice(proxies)
        self.used_proxies.append(proxy)
        return proxy

    def scrap_proxy_list(self):
        raise NotImplementedError

    def get_proxy_list(self):
        # entries added by hand or by a subclass are checked too
        proxies = [p for p in self.all_proxies if proxy_urls(p.get("urls"))]
        if self.proxy_type != ProxyType.ANY:
            proxies = [p for p in proxies if
                       p.get("proxy_type") == self.proxy_type]
        if self.proxy_anonymity != ProxyAnonymity.ANY:
            proxies = [p for p in proxies if
                       p.get("proxy_anonymity") == self.proxy_anonymity]
        return proxies

    def refresh_proxies(self):
        self.all_proxies = _usable(self.scrap_proxy_list())

    def validate(self):
        if self.verbose:
            print("Validating proxies")

        def do_validation(proxy):
            try:
                with requests.Session() as session:
                    guard(session)
                    response = session.get(self.test_url,
                                           proxies=proxy["urls"],
                                           timeout=self.timeout)
                if response.status_code != 200:
                    raise ConnectionError
                if self.verbose:
                    print(proxy["ip"] + ":" + proxy["port"], "OK")
                return True
            except Exception:
                #print("bad proxy, not working or very slow!")
                #print(session.current_proxy)
                #print(e)
                if self.verbose:
                    print(proxy["ip"] + ":" + proxy["port"], "BAD")
                return False

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.workers) \
                as executor:
            # Start the validation operations and mark each future with its
            # proxy
            future_to_proxy = {executor.submit(do_validation, p): p for p in
                               self.get_proxy_list()}
            for future in concurrent.futures.as_completed(future_to_proxy):
                good = future.result()
                proxy = future_to_proxy[future]
                if good:
                    self.good_proxies.append(proxy)
                else:
                    self.bad_proxies.append(proxy)

    def remove_bad_proxies(self):
        for p in self.bad_proxies:
            if p in self.all_proxies:
                self.all_proxies.remove(p)

