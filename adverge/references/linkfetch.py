#!/usr/bin/env python3
"""Link fetching for the curated-source shelf (PART 315 §315.6).

The only rule that matters here: a 200 is not content. A JavaScript shell
answers 200 with almost no text, a paywall answers 200 with a login form, and a
bot wall answers 403 with an HTML page. Calling any of those "ok" is the same
lie as saving an empty file, so every fetch returns a verdict that describes
what was actually obtained:

    ok           text was extracted and is at least `min_chars` long
    empty        the response arrived but carried less text than `min_chars`
    blocked      401/403/429/451 — the site refused the request
    error        a non-2xx status or a transport failure
    too_large    the body exceeded `max_bytes`
    unsupported  scheme is not http/https, or the host resolves to a private,
                 loopback, link-local or reserved address and `allow_private`
                 is false

The network guard resolves the hostname and checks **every** returned address,
so a DNS name that resolves to 127.0.0.1 is refused the same way a literal
`http://127.0.0.1/` is. Redirects are followed manually, at most
`max_redirects` hops, and each hop is re-checked — a redirect to a private
address must not slip past the first check.

A JSON snapshot is returned, never a bare string, so the caller can store the
provenance (URL, status, size, hash, verdict, reason) next to the text.
"""

from __future__ import annotations

import hashlib
import html
import http.client
import ipaddress
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Optional

USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 "
              "PeerForgeAdverge/1.0 (+curated-source-shelf)")

BLOCKED_STATUS = {401, 403, 429, 451}


@dataclass
class FetchResult:
    url: str
    final_url: str = ""
    verdict: str = "error"
    reason: str = ""
    http_status: int = 0
    content_type: str = ""
    bytes_read: int = 0
    sha256: str = ""
    title: str = ""
    text: str = ""
    fetched_at: float = 0.0
    redirects: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _is_public_address(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or
                ip.is_reserved or ip.is_multicast or ip.is_unspecified)


def host_allowed(host: str, allow_private: bool = False) -> tuple[bool, str]:
    """Resolve `host` and require every address to be public."""
    if not host:
        return False, "empty host"
    if allow_private:
        return True, ""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        return False, "cannot resolve host: %s" % exc
    addresses = {str(info[4][0]) for info in infos}
    if not addresses:
        return False, "host resolved to no address"
    for address in addresses:
        if not _is_public_address(address):
            return False, "host resolves to a non-public address (%s)" % address
    return True, ""


def strip_html(markup: str) -> tuple[str, str]:
    """Return (title, text). Script and style content is dropped, not stripped
    of tags, so a page whose body is one script yields an empty text and is
    reported as `empty` rather than being mistaken for content."""
    title = ""
    match = re.search(r"<title[^>]*>(.*?)</title>", markup, re.I | re.S)
    if match:
        title = html.unescape(re.sub(r"\s+", " ", match.group(1))).strip()[:300]
    body = re.sub(r"<(script|style|noscript|template)\b[^>]*>.*?</\1>", " ",
                  markup, flags=re.I | re.S)
    body = re.sub(r"<!--.*?-->", " ", body, flags=re.S)
    body = re.sub(r"<(br|/p|/div|/li|/h[1-6])\b[^>]*>", "\n", body, flags=re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    text = html.unescape(body)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return title, text.strip()


def _decode(raw: bytes, content_type: str) -> str:
    charset = "utf-8"
    match = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    if match:
        charset = match.group(1)
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Return the 3xx response instead of following it, so every hop can be
    re-checked against the address guard. urllib's default handler follows up to
    10 redirects silently, which makes the guard a one-time check on the first
    URL only."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


OPENER = urllib.request.build_opener(_NoRedirect)


def fetch(url: str, timeout: float = 10.0, max_bytes: int = 2_000_000,
          min_chars: int = 200, allow_private: bool = False,
          max_redirects: int = 5) -> FetchResult:
    result = FetchResult(url=url, fetched_at=time.time())
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        result.reason = "unsupported scheme: %s" % (parsed.scheme or "(none)")
        result.verdict = "unsupported"
        return result
    ok, reason = host_allowed(parsed.hostname or "", allow_private)
    if not ok:
        result.reason = reason
        result.verdict = "unsupported"
        return result

    current = url
    text_stream = ""
    for hop in range(max_redirects + 1):
        request = urllib.request.Request(current, headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
            "Accept-Language": "en",
        })
        location = None
        try:
            with OPENER.open(request, timeout=timeout) as response:
                status = getattr(response, "status", 0)
                content_type = response.headers.get("Content-Type", "")
                result.http_status = status
                result.content_type = content_type
                result.final_url = response.geturl()
                raw = response.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    result.verdict = "too_large"
                    result.reason = "body exceeded %d bytes" % max_bytes
                    return result
                result.bytes_read = len(raw)
                result.sha256 = hashlib.sha256(raw).hexdigest()
                text_stream = _decode(raw, content_type)
        except urllib.error.HTTPError as exc:
            result.http_status = exc.code
            if 300 <= exc.code < 400:
                location = exc.headers.get("Location") if exc.headers else None
                if not location:
                    result.verdict = "error"
                    result.reason = "HTTP %d without a Location header" % exc.code
                    return result
            elif exc.code in BLOCKED_STATUS:
                result.verdict = "blocked"
                result.reason = "HTTP %d %s" % (exc.code, exc.reason)
                return result
            else:
                result.verdict = "error"
                result.reason = "HTTP %d %s" % (exc.code, exc.reason)
                return result
        except (urllib.error.URLError, http.client.HTTPException) as exc:
            result.verdict = "error"
            result.reason = "transport failure: %s" % (exc,)
            return result
        except (socket.timeout, TimeoutError):
            result.verdict = "error"
            result.reason = "timed out after %.1fs" % timeout
            return result

        if location is None:
            break

        target = urllib.parse.urljoin(current, location)
        target_parsed = urllib.parse.urlparse(target)
        if target_parsed.scheme not in ("http", "https"):
            result.verdict = "unsupported"
            result.reason = "redirect to unsupported scheme"
            return result
        hop_ok, hop_reason = host_allowed(target_parsed.hostname or "", allow_private)
        if not hop_ok:
            result.verdict = "unsupported"
            result.reason = "redirect refused: %s" % hop_reason
            return result
        result.redirects.append(target)
        current = target
    else:
        result.verdict = "error"
        result.reason = "more than %d redirects" % max_redirects
        return result

    is_html = "html" in (result.content_type or "").lower() or \
              text_stream.lstrip().startswith("<")
    if is_html:
        title, text = strip_html(text_stream)
    else:
        title, text = "", text_stream.strip()
    result.title = title
    result.text = text
    if len(text) < min_chars:
        result.verdict = "empty"
        result.reason = ("%d characters extracted; a page this short is a shell, "
                         "a login form or a bot wall, not content" % len(text))
        return result
    result.verdict = "ok"
    result.reason = "%d characters extracted" % len(text)
    return result


def fetch_bytes(url: str, timeout: float = 10.0, max_bytes: int = 2_000_000,
                allow_private: bool = False,
                max_redirects: int = 5) -> tuple[bytes, str, str]:
    """Fetch a binary payload (an open-access PDF) under the same guard.

    Returns `(raw, verdict, reason)`. The scheme check, the host resolution,
    the per-hop redirect re-check and the byte cap are the ones `fetch` uses;
    the difference is that the body is returned undecoded, because a PDF is not
    text. The research acquisition path calls this instead of opening a socket
    of its own, so INV-5769 ("no raw urllib call to a source URL under
    `adverge/retrieval/`") holds and the SSRF guard has one implementation.
    """
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return b"", "unsupported", "unsupported scheme: %s" % (parsed.scheme or "(none)")
    ok, reason = host_allowed(parsed.hostname or "", allow_private)
    if not ok:
        return b"", "unsupported", reason
    current = url
    for _hop in range(max_redirects + 1):
        request = urllib.request.Request(current, headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/pdf,application/xml,text/plain;q=0.8,*/*;q=0.5",
        })
        location = None
        try:
            with OPENER.open(request, timeout=timeout) as response:
                raw = response.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    return b"", "too_large", "body exceeded %d bytes" % max_bytes
                return raw, "ok", "%d bytes" % len(raw)
        except urllib.error.HTTPError as exc:
            if 300 <= exc.code < 400:
                location = exc.headers.get("Location") if exc.headers else None
                if not location:
                    return b"", "error", "HTTP %d without a Location header" % exc.code
            elif exc.code in BLOCKED_STATUS:
                return b"", "blocked", "HTTP %d %s" % (exc.code, exc.reason)
            else:
                return b"", "error", "HTTP %d %s" % (exc.code, exc.reason)
        except (urllib.error.URLError, http.client.HTTPException) as exc:
            return b"", "error", "transport failure: %s" % (exc,)
        except (socket.timeout, TimeoutError):
            return b"", "error", "timed out after %.1fs" % timeout
        if location is None:
            break
        target = urllib.parse.urljoin(current, location)
        target_parsed = urllib.parse.urlparse(target)
        if target_parsed.scheme not in ("http", "https"):
            return b"", "unsupported", "redirect to unsupported scheme"
        hop_ok, hop_reason = host_allowed(target_parsed.hostname or "", allow_private)
        if not hop_ok:
            return b"", "unsupported", "redirect refused: %s" % hop_reason
        current = target
    return b"", "error", "more than %d redirects" % max_redirects


def snapshot_record(result: FetchResult) -> dict:
    """The stored snapshot: everything except the text, which goes to its own
    file so the index stays small."""
    data = result.as_dict()
    data.pop("text", None)
    return data


def text_path_name(result: FetchResult) -> str:
    return "snapshots/%s.txt" % (result.sha256[:16] or "unknown")
