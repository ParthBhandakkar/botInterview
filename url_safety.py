"""url_safety.py — Public HTTP(S) fetch with SSRF and size guards.

Residual risk: DNS can change between getaddrinfo and connect (TOCTOU /
rebinding). This module re-resolves and re-validates every redirect hop,
but it does not pin the TCP socket to the resolved address.
"""

import ipaddress
import socket
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
DEFAULT_TIMEOUT = 12
ALLOWED_SCHEMES = frozenset(("http", "https"))
ALLOWED_PORTS = frozenset((80, 443, None))
BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".localhost")
BLOCKED_HOSTS = frozenset(
    (
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "metadata",
        "metadata.google.internal",
    )
)
TEXT_TYPES = (
    "text/html",
    "text/plain",
    "text/xml",
    "application/xhtml+xml",
    "application/xml",
    "application/json",
    "application/ld+json",
)


class UrlSafetyError(ValueError):
    """Raised when a URL or response is not safe to fetch."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def resolve_host(hostname):
    infos = socket.getaddrinfo(hostname, None)
    return sorted({item[4][0] for item in infos})


def ip_is_blocked(raw):
    try:
        addr = ipaddress.ip_address(raw)
    except ValueError:
        return True
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        or addr.is_multicast
    )


def _hostname(parsed):
    host = (parsed.hostname or "").strip().lower()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    return host


def assert_public_url(url, resolve_fn=resolve_host, resolve=True):
    """Reject credentials, private hosts, and non-HTTP(S) schemes."""
    parsed = urlparse(url or "")
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise UrlSafetyError("only http/https URLs are allowed")
    if parsed.username or parsed.password:
        raise UrlSafetyError("URLs with credentials are blocked")
    host = _hostname(parsed)
    if not host:
        raise UrlSafetyError("URL is missing a host")
    if parsed.port not in ALLOWED_PORTS and parsed.port not in (80, 443):
        raise UrlSafetyError("only ports 80 and 443 are allowed")
    if host in BLOCKED_HOSTS or any(host.endswith(suffix) for suffix in BLOCKED_HOST_SUFFIXES):
        raise UrlSafetyError("host is not a public internet name")
    try:
        as_ip = ipaddress.ip_address(host)
    except ValueError:
        as_ip = None
    if as_ip is not None:
        if ip_is_blocked(str(as_ip)):
            raise UrlSafetyError("literal IP is not a public address")
        return (url, [str(as_ip)])
    if not resolve:
        return (url, [])
    try:
        ips = list(resolve_fn(host) or [])
    except (socket.gaierror, OSError, ValueError) as exc:
        raise UrlSafetyError("host could not be resolved") from exc
    if not ips:
        raise UrlSafetyError("host resolved to no addresses")
    for ip in ips:
        if ip_is_blocked(ip):
            raise UrlSafetyError("host resolves to a private or metadata address")
    return (url, ips)


def _content_type_ok(header):
    raw = (header or "").split(";", 1)[0].strip().lower()
    if not raw:
        return True
    return raw in TEXT_TYPES or raw.startswith("text/")


def _read_capped(response, limit=MAX_BYTES):
    chunks = []
    total = 0
    while True:
        piece = response.read(65536)
        if not piece:
            break
        total += len(piece)
        if total > limit:
            raise UrlSafetyError("response larger than 2 MB")
        chunks.append(piece)
    return b"".join(chunks)


def _redirect_url(current, headers):
    location = headers.get("Location") or headers.get("location") or ""
    if not location:
        raise UrlSafetyError("redirect missing Location")
    return urljoin(current, location)


def safe_fetch(
    url,
    timeout=DEFAULT_TIMEOUT,
    opener_fn=None,
    resolve_fn=resolve_host,
    user_agent=USER_AGENT,
):
    """Fetch a public URL. Returns (canonical_url, body_bytes, content_type)."""
    current = url
    opener = opener_fn() if opener_fn else build_opener(_NoRedirect)
    for _hop in range(MAX_REDIRECTS + 1):
        assert_public_url(current, resolve_fn=resolve_fn)
        request = Request(current, headers={"User-Agent": user_agent})
        try:
            response = opener.open(request, timeout=timeout)
        except HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308):
                current = _redirect_url(current, exc.headers)
                continue
            raise UrlSafetyError("HTTP {}".format(exc.code)) from exc
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            raise UrlSafetyError("fetch failed") from exc
        with response:
            content_type = response.headers.get("Content-Type") or ""
            if not _content_type_ok(content_type):
                raise UrlSafetyError("content type is not HTML or text")
            content_length = response.headers.get("Content-Length")
            try:
                if content_length and int(content_length) > MAX_BYTES:
                    raise UrlSafetyError("response larger than 2 MB")
            except (TypeError, ValueError):
                pass
            body = _read_capped(response)
            canonical = response.geturl() or current
            assert_public_url(canonical, resolve_fn=resolve_fn)
            return canonical, body, content_type
    raise UrlSafetyError("too many redirects")
