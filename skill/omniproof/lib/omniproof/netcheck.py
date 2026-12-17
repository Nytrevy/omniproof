"""Opt-in check that remote links exist. Off by default: OMNIPROOF sends nothing over the network unless the USER turns
it on in .omniproof/config.json (`"network": {"link_check": true}`); a contract alone cannot turn it on.

What it sends: one HEAD request (GET if HEAD is refused) per URL already written in the document, with a generic
User-Agent, no cookies and no body. Private, loopback, link-local and reserved addresses are refused, also after a
redirect, so a document cannot use it to probe the user's network. It proves a page exists, never what it says.
"""
from __future__ import annotations

import ipaddress
import socket
import urllib.error
import urllib.request
from urllib.parse import urljoin, urlparse

UA = "omniproof-linkcheck/1.0 (+existence check only)"


def _public(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError, OSError):
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return True


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # every hop is re-checked by hand
        return None


_OPENER = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPHandler, urllib.request.HTTPSHandler)


def check_url(url: str, timeout: float = 8.0, max_redirects: int = 3) -> tuple[bool, str]:
    """(exists, detail)."""
    for _ in range(max_redirects + 1):
        u = urlparse(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            return False, "not an http(s) URL"
        if not _public(u.hostname):
            return False, "host does not resolve to a public address (refused)"
        for method in ("HEAD", "GET"):
            req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, "Range": "bytes=0-0"})
            try:
                with _OPENER.open(req, timeout=timeout) as r:
                    return True, f"HTTP {r.status}"
            except urllib.error.HTTPError as e:
                if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                    url = urljoin(url, e.headers["Location"])
                    break
                if method == "HEAD" and e.code in (403, 405, 501):
                    continue  # some servers refuse HEAD
                return False, f"HTTP {e.code}"
            except (urllib.error.URLError, socket.timeout, OSError, ValueError) as e:
                return False, f"unreachable: {getattr(e, 'reason', e)}"[:120]
        else:
            return False, "no answer"
    return False, "too many redirects"
