"""Portable guarded byte fetch for open-access cited PDFs (stdlib only).

This small copy lets `adverge.literature` work in every PeerForge product
without depending on the research app's curated-shelf module. Scheme, host
resolution, redirect hops and byte limits are checked before any body is read.
"""
from __future__ import annotations

import ipaddress
import socket
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "PeerForgeLiterature/1.0 (+citation-audit)"


def _public(host: str) -> tuple[bool, str]:
    if not host:
        return False, "empty host"
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        return False, "cannot resolve host: %s" % exc
    for info in infos:
        try:
            ip = ipaddress.ip_address(str(info[4][0]))
        except ValueError:
            return False, "invalid resolved address"
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False, "host resolves to a non-public address (%s)" % ip
    return True, ""


def fetch_bytes(url: str, timeout: float = 12.0, max_bytes: int = 12 * 1024 * 1024,
                max_redirects: int = 5) -> tuple[bytes, str, str]:
    parsed = urllib.parse.urlparse(str(url or ""))
    if parsed.scheme not in ("http", "https"):
        return b"", "unsupported", "unsupported scheme"
    ok, reason = _public(parsed.hostname or "")
    if not ok:
        return b"", "unsupported", reason
    current = str(url)
    opener = urllib.request.build_opener(_NoRedirect())
    for _hop in range(max_redirects + 1):
        request = urllib.request.Request(current, headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/pdf,application/xml,text/plain;q=0.8,*/*;q=0.5",
        })
        try:
            with opener.open(request, timeout=timeout) as response:
                raw = response.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    return b"", "too_large", "body exceeded %d bytes" % max_bytes
                return raw, "ok", "%d bytes" % len(raw)
        except urllib.error.HTTPError as exc:
            if 300 <= exc.code < 400 and exc.headers:
                location = exc.headers.get("Location")
                if not location:
                    return b"", "error", "redirect without Location"
                target = urllib.parse.urljoin(current, location)
                target_parsed = urllib.parse.urlparse(target)
                if target_parsed.scheme not in ("http", "https"):
                    return b"", "unsupported", "redirect to unsupported scheme"
                hop_ok, hop_reason = _public(target_parsed.hostname or "")
                if not hop_ok:
                    return b"", "unsupported", "redirect refused: %s" % hop_reason
                current = target
                continue
            if exc.code in (401, 403, 429, 451):
                return b"", "blocked", "HTTP %d %s" % (exc.code, exc.reason)
            return b"", "error", "HTTP %d %s" % (exc.code, exc.reason)
        except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as exc:
            return b"", "error", "transport failure: %s" % exc
    return b"", "error", "more than %d redirects" % max_redirects


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
