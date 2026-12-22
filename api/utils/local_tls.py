import ssl

import requests


class _LocalAdapter(requests.adapters.HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        # The local Synology and Pi-hole CAs lack strict-profile keyUsage
        # extensions. PROTOCOL_TLS_CLIENT still checks the chain and hostname.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        super().init_poolmanager(*args, ssl_context=context, **kwargs)


def local_request(method: str, url: str, ca: str, **kwargs) -> requests.Response:
    with requests.Session() as client:
        client.trust_env = False
        client.mount("https://", _LocalAdapter())
        return client.request(
            method, url, verify=ca, timeout=(5, 20), allow_redirects=False, **kwargs
        )
