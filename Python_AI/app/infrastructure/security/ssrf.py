from __future__ import annotations

import ipaddress
import socket
import threading
import time
from urllib.parse import urlparse

from app.core.exceptions import AppError

_CLOUD_METADATA_HOSTS = frozenset({
    "169.254.169.254",
    "metadata.google.internal",
    "metadata.goog",
    "100.100.100.200",
})


class SSRFValidationError(AppError):
    """Raised when an external URL fails SSRF, allowlist, or scheme validation."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=400, error_code="ssrf_blocked")


def _parse_allowlist(allowed_domains: str) -> set[str]:
    return {
        d.strip().lower()
        for d in (allowed_domains or "").split(",")
        if d.strip()
    }


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address, *, allow_localhost: bool) -> bool:
    if ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_reserved or ip_obj.is_unspecified:
        return True
    if ip_obj.is_loopback:
        return not allow_localhost
    if ip_obj.is_private:
        return True
    return False


def validate_external_url(
    raw_url: str,
    *,
    allowed_domains: str = "",
    allow_localhost: bool = False,
) -> str:
    """
    Validate an external integration URL against scheme, cloud metadata, private IP,
    and domain allowlist rules.
    """
    url = (raw_url or "").strip()
    if not url:
        raise SSRFValidationError("Target URL must not be empty.")

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise SSRFValidationError("Only http and https URLs are permitted.")
    if parsed.username or parsed.password:
        raise SSRFValidationError("Embedded credentials in URLs are not permitted.")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise SSRFValidationError("Target URL is missing a valid hostname.")
    if hostname in _CLOUD_METADATA_HOSTS:
        raise SSRFValidationError("Access to cloud metadata endpoints is forbidden.")

    allowlist = _parse_allowlist(allowed_domains)
    if allowlist and hostname not in allowlist:
        # Also allow subdomain match for explicit domain entries (not raw IPs)
        if not any(hostname.endswith(f".{domain}") for domain in allowlist if not domain.replace(".", "").isdigit()):
            raise SSRFValidationError(f"Host '{hostname}' is not in the configured domain allowlist.")

    # Check literal IP addresses directly
    try:
        ip_obj = ipaddress.ip_address(hostname)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        if _is_forbidden_ip(ip_obj, allow_localhost=allow_localhost):
            raise SSRFValidationError("Target IP address is blocked by SSRF policy.")
        return url

    # For hostnames, check localhost explicitly then resolve DNS if non-local
    if hostname in {"localhost", "localhost.localdomain"}:
        if not allow_localhost:
            raise SSRFValidationError("Localhost targets are blocked by SSRF policy.")
        return url

    try:
        infos = socket.getaddrinfo(hostname, None)
        for info in infos:
            addr_str = info[4][0]
            resolved_ip = ipaddress.ip_address(addr_str)
            if _is_forbidden_ip(resolved_ip, allow_localhost=allow_localhost):
                raise SSRFValidationError("Resolved target IP is blocked by SSRF policy.")
    except socket.gaierror:
        # Allow if explicitly allowlisted (e.g., offline test hostnames); otherwise fail closed
        if hostname not in allowlist:
            raise SSRFValidationError(f"Unable to resolve target host '{hostname}'.")

    return url


def validate_redirect_url(
    redirect_url: str,
    *,
    allowed_domains: str = "",
    allow_localhost: bool = False,
) -> str:
    """Validate HTTP redirect targets using the same SSRF and allowlist checks."""
    return validate_external_url(
        redirect_url,
        allowed_domains=allowed_domains,
        allow_localhost=allow_localhost,
    )


class RateLimiter:
    """Simple in-memory sliding-window rate limiter for admin and executor endpoints."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self._max_requests = max(1, int(max_requests))
        self._window_seconds = max(1, int(window_seconds))
        self._buckets: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self._window_seconds
        with self._lock:
            hits = [ts for ts in self._buckets.get(key, []) if ts > cutoff]
            if len(hits) >= self._max_requests:
                raise AppError(
                    "Rate limit exceeded. Please retry later.",
                    status_code=429,
                    error_code="rate_limit_exceeded",
                )
            hits.append(now)
            self._buckets[key] = hits
